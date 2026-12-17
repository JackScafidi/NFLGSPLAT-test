"""tests/synth_play.py: the synthetic play is what it claims (ground truth consistent, feet planted,
cameras framing the players, the keypoints' corruption as specified) and the baseline and the metrics run."""
from __future__ import annotations

import time

import numpy as np
import pytest

from nfl_gsplat.pose.forward_kinematics import (SMPLX_BODY_PARENTS, axis_angle_to_matrix, fk_forward,
                                                 posed_joint_positions)
from nfl_gsplat.pose.leg_refit import fk_joints_batch, project
from tests.synth_play import (FOOT_OF_SIDE, HEIGHT, LIMB_REPROJ, OBSERVED, REST, WIDTH, SyntheticPlay,
                              _FastForward, _refit_player, baseline_fit, joints_from_params,
                              make_synthetic_play, metrics)


@pytest.fixture(scope="module")
def play() -> SyntheticPlay:
    return make_synthetic_play(seed=0, n_players=3, T=96)


def _project_all(play, X):
    P, T, n = X.shape[:3]
    return project(play.K[None], play.R[None], play.t[None], np.broadcast_to(X[:, :, None], (P, T, 2, n, 3)))


def test_rest_is_the_leg_refit_skeleton():
    from tests.test_leg_refit import REST as LEG_REST

    np.testing.assert_array_equal(REST, LEG_REST)


def test_make_is_fast_seeded_and_shaped():
    t0 = time.process_time()                                                  # CPU time: the box may be busy
    a = make_synthetic_play(seed=3, n_players=3, T=96)
    assert time.process_time() - t0 < 5.0
    b = make_synthetic_play(seed=3, n_players=3, T=96)
    np.testing.assert_array_equal(a.uv, b.uv)
    np.testing.assert_array_equal(a.p_contact, b.p_contact)
    P, T, V = 3, 96, 2
    shapes = {"rest": (P, 22, 3), "foot_rest": (P, 6, 3), "frames": (T,), "body_pose": (P, T, 21, 3),
              "global_orient": (P, T, 3), "transl": (P, T, 3), "joints": (P, T, 22, 3), "feet": (P, T, 6, 3),
              "stance": (P, T, 2), "K": (T, V, 3, 3), "R": (T, V, 3, 3), "t": (T, V, 3),
              "uv": (P, T, V, 22, 2), "conf": (P, T, V, 22), "uv_feet": (P, T, V, 6, 2),
              "conf_feet": (P, T, V, 6), "p_contact": (P, T, 2)}
    for name, shape in shapes.items():
        assert getattr(a, name).shape == shape, name
    assert a.stance.dtype == bool
    assert {"jog", "sprint"} <= set(a.kinds)
    for p, k in enumerate(a.kinds):
        v = a.speed[p]
        if k == "jog":
            assert 2.0 <= v.min() and v.max() <= 3.0
        elif k == "sprint":
            assert 6.0 <= v.min() and v.max() <= 8.0


def test_ground_truth_is_forward_kinematics(play):
    for p in range(play.n_players):
        aa = np.concatenate([play.global_orient[p][:, None], play.body_pose[p]], axis=1)
        Rm = axis_angle_to_matrix(aa)
        np.testing.assert_allclose(fk_joints_batch(play.rest[p], Rm, play.transl[p]), play.joints[p], atol=1e-9)
        t = 40
        np.testing.assert_allclose(posed_joint_positions(play.rest[p], SMPLX_BODY_PARENTS, Rm[t],
                                                         transl=play.transl[p, t]), play.joints[p, t], atol=1e-9)
    J, F = joints_from_params(play, play.body_pose, play.global_orient, play.transl, with_feet=True)
    np.testing.assert_allclose(J, play.joints, atol=1e-9)
    np.testing.assert_allclose(F, play.feet, atol=1e-9)
    # the foot points are where the SPEC's rule puts them: G_parent @ (foot_rest - rest[parent]) + P_parent
    # (checked for the heels, whose parent is the ankle: its global rotation from a second FK)
    from tests.synth_play import fk_global

    G, P = fk_global(play.rest[0], axis_angle_to_matrix(
        np.concatenate([play.global_orient[0][:, None], play.body_pose[0]], axis=1)), play.transl[0])
    heel_l = P[:, 7] + G[:, 7] @ (play.foot_rest[0, 2] - play.rest[0, 7])
    np.testing.assert_allclose(heel_l, play.feet[0, :, 2], atol=1e-12)


def test_rest_feet_and_statures_are_plausible(play):
    for p in range(play.n_players):
        s = play.rest[p, 7, 1] / REST[7, 1]
        assert 0.95 <= s <= 1.08
        np.testing.assert_allclose(play.rest[p], REST * s, atol=1e-12)
        for side, ankle in ((0, 7), (1, 8)):
            big, small, heel = (play.foot_rest[p, i] - play.rest[p, ankle] for i in FOOT_OF_SIDE[side])
            assert -0.07 * s < heel[2] < -0.05 * s and heel[1] == pytest.approx(-0.08 * s)
            assert 0.15 * s <= big[2] <= 0.18 * s and big[1] == pytest.approx(-0.08 * s)
            outward = 1.0 if side == 0 else -1.0                       # +x is the left foot's outside
            assert (small[0] - big[0]) * outward > 0.03 * s


def test_planted_feet_do_not_move_and_sprinters_fly(play):
    pair = play.stance[:, :-1] & play.stance[:, 1:]
    assert pair.sum() > 50
    d = np.linalg.norm(np.diff(play.joints[:, :, [7, 8]], axis=1), axis=-1)
    assert d[pair].max() < 1e-9
    for side in (0, 1):
        pts = play.feet[:, :, list(FOOT_OF_SIDE[side])]
        dp = np.linalg.norm(np.diff(pts, axis=1), axis=-1)
        assert dp[pair[..., side]].max() < 1e-9
        assert np.abs(pts[play.stance[..., side]][..., 2]).max() < 1e-9     # flat on the turf
    assert play.feet[..., 2].min() > -1e-9                                    # never in the turf
    # swing feet move, and every sprinter has frames with both feet in the air
    assert d[~play.stance[:, 1:] & ~play.stance[:, :-1]].mean() > 0.03
    for p, k in enumerate(play.kinds):
        if k == "sprint":
            assert (~play.stance[p].any(-1)).mean() > 0.3
    # the cut turns the heading
    p = int(np.flatnonzero(play.cut_frame >= 0)[0])
    vel = np.diff(play.joints[p, :, 0, :2], axis=0)
    c = int(play.cut_frame[p])
    h0 = np.arctan2(*vel[max(c - 12, 0):c - 2].mean(0)[::-1])
    h1 = np.arctan2(*vel[c + 12:c + 22].mean(0)[::-1])
    assert abs((h1 - h0 + np.pi) % (2 * np.pi) - np.pi) > np.deg2rad(10)


def test_players_are_in_frame_and_the_cameras_pan(play):
    X = np.concatenate([play.joints, play.feet], axis=2)
    uv, z = _project_all(play, X)
    assert (z > 30).all()
    assert (uv[..., 0] > 0).all() and (uv[..., 0] < WIDTH).all()
    assert (uv[..., 1] > 0).all() and (uv[..., 1] < HEIGHT).all()
    height = uv[..., 1].max(-1) - uv[..., 15, 1]                             # sole to head joint, px
    assert 80 < np.median(height) < 170
    for v in range(2):
        f = play.K[:, v, 0, 0]
        assert 3000 < f.min() and f.max() < 9000
        ang = np.arccos(np.clip((np.einsum("tij,ij->t", play.R[:, v], play.R[0, v]) - 1) / 2, -1, 1))
        assert ang[-1] > 1e-3                                                 # the camera turned
    centres = [-play.R[0, v].T @ play.t[0, v] for v in range(2)]
    assert 15 <= centres[0][2] <= 25 and 10 <= centres[1][2] <= 18
    pel = play.joints[:, 0, 0].mean(0)
    assert 40 < np.linalg.norm(centres[0][:2] - pel[:2]) < 70
    assert 50 < np.linalg.norm(centres[1][:2] - pel[:2]) < 90


def test_only_coco_joints_are_observed_and_conf_is_gated(play):
    unobs = [j for j in range(22) if j not in OBSERVED]
    assert (play.conf[..., unobs] == 0).all()
    c = play.conf[play.conf > 0]
    assert c.min() >= 0.3 and c.max() <= 0.95
    assert (play.uv[play.conf == 0] == 0).all()
    assert (play.uv_feet[play.conf_feet == 0] == 0).all()
    seen = (play.conf[..., list(OBSERVED)] > 0).mean()
    assert 0.65 < seen < 0.92                                                 # dropouts, misses, occlusions


def test_keypoint_noise_outliers_and_hip_bias():
    clean = make_synthetic_play(seed=1, n_players=2, T=48, noise_px=0.0, outlier_frac=0.0, swap_rate=0.0)
    uv, _z = _project_all(clean, clean.joints)
    ok = clean.conf > 0
    lim = list(LIMB_REPROJ)
    np.testing.assert_allclose(clean.uv[..., lim, :][ok[..., lim]], uv[..., lim, :][ok[..., lim]], atol=1e-9)
    # the COCO hips are not the SMPL-X hips: a few px off with no noise at all
    hip = np.linalg.norm(clean.uv[..., 1, :] - uv[..., 1, :], axis=-1)[ok[..., 1]]
    assert np.median(hip) > 1.0
    noisy = make_synthetic_play(seed=1, n_players=2, T=48, noise_px=3.0, outlier_frac=0.05, swap_rate=0.0)
    e = np.linalg.norm(noisy.uv[..., lim, :] - uv[..., lim, :], axis=-1)[(noisy.conf > 0)[..., lim]]
    assert 2.5 < np.median(e) < 4.5                                            # Rayleigh median 1.18 sigma
    assert 0.01 < (e > 15).mean() < 0.08                                       # the outliers
    swapped = make_synthetic_play(seed=1, n_players=2, T=48, noise_px=0.0, outlier_frac=0.0, swap_rate=0.05)
    e = np.linalg.norm(swapped.uv[..., lim, :] - uv[..., lim, :], axis=-1)[(swapped.conf > 0)[..., lim]]
    assert (e > 5).any()                                                       # some limb pair carries the other side


def test_occlusion_runs_take_the_legs_of_one_view():
    a = make_synthetic_play(seed=2, n_players=2, T=64, dropout=0.0, miss_rate=0.0, occlusion_runs=0)
    b = make_synthetic_play(seed=2, n_players=2, T=64, dropout=0.0, miss_rate=0.0, occlusion_runs=3)
    legs = [0, 1, 2, 4, 5, 7, 8]
    lost = (a.conf[..., legs] > 0) & (b.conf[..., legs] == 0)
    run = lost.all(-1)                                                         # [P, T, V]: all legs gone
    assert run.sum() >= 5
    arms = [16, 17, 18, 19, 20, 21]
    assert ((b.conf[..., arms] > 0) == (a.conf[..., arms] > 0)).all()          # the arms stay


def test_contact_probability_follows_the_stance(play):
    pc, st = play.p_contact, play.stance
    assert pc.min() >= 0 and pc.max() <= 1
    assert pc[st].mean() > 0.6 and pc[~st].mean() < 0.35
    agree = ((pc > 0.5) == st).mean()
    assert 0.75 < agree < 0.99                                                 # delays and wrong frames


def test_metrics_of_the_truth_are_zero(play):
    m = metrics(play, play.joints, play.feet)
    for k in ("mpjpe_m", "mpjpe_legs_m", "mpjpe_arms_m", "ankle_err_m", "skate_cm_per_frame", "jitter_excess",
              "feet_err_m", "skate_feet_cm_per_frame"):
        assert abs(m[k]) < 1e-9, k
    assert m["valid_frac"] == 1.0
    assert m["min_ankle_z"] > 0.07
    assert 3.0 < m["reproj_limbs_px"] < 12.0                                   # noise and outliers, not zero
    assert m["jitter_gt"] > 0


def test_metrics_see_errors(play):
    rng = np.random.default_rng(0)
    E = play.joints + rng.normal(0, 0.02, play.joints.shape)
    E[0, 10:20] = np.nan
    m = metrics(play, E)
    assert 0.025 < m["mpjpe_m"] < 0.04                                         # 0.02 * sqrt(8 / pi) * ...
    assert m["valid_frac"] == pytest.approx(1 - 10 / (3 * 96))
    assert m["skate_cm_per_frame"] > 1.0
    assert m["jitter_excess"] > 0.02
    assert m["reproj_limbs_px"] > metrics(play, play.joints)["reproj_limbs_px"]


def test_fast_forward_is_fk_forward(play):
    rng = np.random.default_rng(4)
    slow, fast = fk_forward(play.rest[1]), _FastForward(play.rest[1])
    for p in rng.normal(0, 0.6, (10, 69)):
        np.testing.assert_allclose(fast(p), slow(p), atol=1e-12)
    p = np.zeros(69)
    p[66:] = [1.0, 2.0, 3.0]
    np.testing.assert_allclose(fast(p), play.rest[1] + [1.0, 2.0, 3.0], atol=1e-12)


def test_baseline_runs_on_a_short_play():
    small = make_synthetic_play(seed=5, n_players=1, T=24)
    out = baseline_fit(small, workers=1)
    assert out["body_pose"].shape == (1, 24, 21, 3) and out["valid"].shape == (1, 24)
    assert out["transl"].shape == (1, 24, 3) and out["global_orient"].shape == (1, 24, 3)
    assert out["tri_joints"].shape == (1, 24, 22, 3)
    v = out["valid"][0]
    assert v.mean() >= 0.5
    assert np.isfinite(out["joints"][0, v]).all() and np.isnan(out["joints"][0, ~v]).all()
    assert np.isnan(out["body_pose"][0, ~v]).all()
    tri_ok = np.isfinite(out["tri_joints"][0]).all(-1)
    assert not tri_ok[:, [3, 6, 9, 10, 11, 13, 14]].any()                     # no COCO keypoint, no 3-D joint
    m = metrics(small, out["joints"])
    assert 0.02 < m["mpjpe_m"] < 0.25                                          # works, and is not perfect
    assert m["skate_cm_per_frame"] > 0.5
    inline = baseline_fit(small, workers=0, max_iter=1)                        # the in-process path runs too
    assert inline["valid"].shape == (1, 24)


@pytest.mark.slow
def test_fast_refit_matches_refit_player():
    from nfl_gsplat.pose.fuse_smplx import SMPLXFitConfig

    small = make_synthetic_play(seed=6, n_players=1, T=8, noise_px=0.0, outlier_frac=0.0, dropout=0.0)
    cfg = SMPLXFitConfig(min_valid_joints=6, min_frame_validity_frac=0.5, temporal_weight=0.3, f_scale=0.1)
    target = small.joints[0].copy()
    target[:, [3, 6, 9, 10, 11, 13, 14]] = np.nan
    a = _refit_player(target, small.rest[0], cfg, fast=True)
    b = _refit_player(target, small.rest[0], cfg, fast=False)
    Ja = joints_from_params(small, a[0][None], a[1][None], a[2][None])
    Jb = joints_from_params(small, b[0][None], b[1][None], b[2][None])
    assert np.abs(Ja - Jb).max() < 1e-3
