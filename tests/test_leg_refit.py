"""pose.leg_refit (F09) on a synthetic jog: a skeleton with SMPL-X's tree, feet planted by inverse
kinematics, two broadcast-like cameras and noisy keypoints."""
from __future__ import annotations

import numpy as np
import pytest
from scipy.optimize import least_squares

from nfl_gsplat.pose.forward_kinematics import (SMPLX_BODY_PARENTS, axis_angle_to_matrix,
                                                 posed_joint_positions)
from nfl_gsplat.pose.leg_refit import (ANKLES, LegObservations, LegRefitConfig, _Problem, fk_joints_batch,
                                       project, refit_legs, skate_per_frame)

# Rest skeleton in SMPL-X's own frame (y up, z forward, x to the body's left), metres.
REST = np.array([
    [0.00, 0.00, 0.0],                                   # 0 pelvis
    [0.09, -0.08, 0.0], [-0.09, -0.08, 0.0],             # 1, 2 hips
    [0.00, 0.10, 0.0],                                   # 3 spine1
    [0.10, -0.48, 0.0], [-0.10, -0.48, 0.0],             # 4, 5 knees
    [0.00, 0.23, 0.0],                                   # 6 spine2
    [0.10, -0.88, 0.0], [-0.10, -0.88, 0.0],             # 7, 8 ankles
    [0.00, 0.35, 0.0],                                   # 9 spine3
    [0.10, -0.94, 0.12], [-0.10, -0.94, 0.12],           # 10, 11 feet
    [0.00, 0.55, 0.0],                                   # 12 neck
    [0.08, 0.47, 0.0], [-0.08, 0.47, 0.0],               # 13, 14 collars
    [0.00, 0.70, 0.0],                                   # 15 head
    [0.18, 0.47, 0.0], [-0.18, 0.47, 0.0],               # 16, 17 shoulders
    [0.20, 0.20, 0.0], [-0.20, 0.20, 0.0],               # 18, 19 elbows
    [0.20, -0.05, 0.0], [-0.20, -0.05, 0.0],             # 20, 21 wrists
])
GO = np.array([np.pi / 2, 0.0, 0.0])                     # SMPL frame -> world z-up; the body faces world -y
PELVIS_Z = 0.86                                          # hip at 0.78: a slightly bent stance leg
V = 0.035                                                # m/frame forward (about 2.1 m/s)
CYCLE, STANCE = 24, 14


def look_at(eye, target, f=2000.0, w=1920, h=1080):
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    zc = target - eye
    zc /= np.linalg.norm(zc)
    xc = np.cross(zc, [0, 0, 1.0])
    xc /= np.linalg.norm(xc)
    yc = np.cross(zc, xc)
    R = np.stack([xc, yc, zc])
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]]), R, -R @ eye


def gait_targets(T):
    """Pelvis path and per-foot ankle targets with stance labels: each foot planted for STANCE frames
    of every CYCLE at the point under its hip at mid-stance, and an arc between plants."""
    pel = np.stack([np.zeros(T), -V * np.arange(T), np.full(T, PELVIS_Z)], axis=1)
    targets = np.zeros((T, 2, 3))
    stance = np.zeros((T, 2), bool)
    for k, (lat, phase) in enumerate(((0.10, 0), (-0.10, CYCLE // 2))):
        plants = []
        for s0 in range(-CYCLE + phase, T + CYCLE, CYCLE):
            plants.append((s0, s0 + STANCE, -V * (s0 + STANCE / 2.0)))
        for t in range(T):
            for i, (a, b, y) in enumerate(plants):
                if a <= t < b:
                    targets[t, k] = (lat, y, 0.08)
                    stance[t, k] = True
                    break
                nxt = plants[i + 1] if i + 1 < len(plants) else None
                if nxt and b <= t < nxt[0]:
                    s = (t - b + 0.5) / (nxt[0] - b)
                    targets[t, k] = (lat, y + s * (nxt[2] - y), 0.08 + 0.12 * np.sin(np.pi * s))
                    break
    return pel, targets, stance


def solve_ik(rest, pel, targets):
    """Hip and knee flexion per frame and leg that put each ankle on its target."""
    T = len(pel)
    bp = np.zeros((T, 21, 3))
    bp[:, 15, 2], bp[:, 16, 2] = -0.2, 0.2                 # arms a little out (shoulders)
    for t in range(T):
        for k, (hip_row, knee_row) in enumerate(((0, 3), (1, 4))):
            def res(q, t=t, k=k, hip_row=hip_row, knee_row=knee_row):
                b = bp[t].copy()
                b[hip_row, 0], b[knee_row, 0] = q
                R = axis_angle_to_matrix(np.concatenate([GO[None], b]))
                J = posed_joint_positions(rest, SMPLX_BODY_PARENTS, R, transl=pel[t])
                return J[ANKLES[k]] - targets[t, k]
            q = least_squares(res, [-0.3, 0.5], bounds=([-2.0, 0.0], [1.5, 2.5])).x
            bp[t, hip_row, 0], bp[t, knee_row, 0] = q
    return bp


@pytest.fixture(scope="module")
def scene():
    rng = np.random.default_rng(7)
    T = 48
    pel, targets, stance = gait_targets(T)
    bp = solve_ik(REST, pel, targets)
    go = np.tile(GO, (T, 1))
    R = axis_angle_to_matrix(np.concatenate([go[:, None], bp], axis=1))
    J = fk_joints_batch(REST, R, pel)
    cams = [look_at([30.0, -0.8, 12.0], [0, -0.8, 0.8]), look_at([0.0, -45.0, 10.0], [0, -0.8, 0.8])]
    K = np.stack([np.stack([c[0] for c in cams])] * T)
    Rc = np.stack([np.stack([c[1] for c in cams])] * T)
    tc = np.stack([np.stack([c[2] for c in cams])] * T)
    uv, _z = project(K, Rc, tc, np.broadcast_to(J[:, None], (T, 2, 22, 3)))
    uv = uv + rng.normal(0, 3.0, uv.shape)
    conf = np.full((T, 2, 22), 0.9)
    conf[rng.random(conf.shape) < 0.1] = 0.0
    obs = LegObservations(K=K, R=Rc, t=tc, uv=uv, conf=conf)
    # The fit to correct: legs off by a smooth wobble and the pelvis a few cm off (a per-frame fit's error).
    phase = np.arange(T)[:, None]
    noisy = bp.copy()
    for row, amp in ((0, 0.25), (1, 0.25), (3, 0.3), (4, 0.3)):
        noisy[:, row, 0] += amp * np.sin(0.45 * phase[:, 0] + row)
        noisy[:, row, 1] += 0.08 * np.cos(0.3 * phase[:, 0] + row)
    tr_noisy = pel + rng.normal(0, 0.02, pel.shape)
    p_contact = np.where(stance, 0.95, 0.05)
    return dict(T=T, frames=np.arange(T), J=J, bp=bp, go=go, pel=pel, obs=obs, noisy=noisy,
                tr_noisy=tr_noisy, p_contact=p_contact, stance=stance)


def test_fk_batch_matches_the_per_frame_fk():
    rng = np.random.default_rng(0)
    aa = rng.normal(0, 0.4, (5, 22, 3))
    tr = rng.normal(0, 1, (5, 3))
    R = axis_angle_to_matrix(aa)
    got = fk_joints_batch(REST, R, tr)
    for t in range(5):
        np.testing.assert_allclose(got[t], posed_joint_positions(REST, SMPLX_BODY_PARENTS, R[t], transl=tr[t]),
                                   atol=1e-12)


def test_the_ground_truth_plants_its_feet(scene):
    # The synthetic data are what the test claims: planted ankles do not slide.
    assert skate_per_frame(scene["J"], np.arange(scene["T"]), scene["p_contact"]) < 1e-3


def test_sparsity_covers_every_dependence():
    rng = np.random.default_rng(3)
    T = 5
    bp = rng.normal(0, 0.2, (T, 21, 3))
    go = np.tile(GO, (T, 1))
    tr = np.c_[np.zeros(T), -0.03 * np.arange(T), np.full(T, PELVIS_Z)]
    K, R, t = look_at([30.0, 0, 12.0], [0, 0, 0.8])
    obs = LegObservations(K=np.tile(K, (T, 1, 1, 1)), R=np.tile(R, (T, 1, 1, 1)), t=np.tile(t, (T, 1, 1)),
                          uv=rng.normal(960, 50, (T, 1, 22, 2)), conf=np.full((T, 1, 22), 0.9))
    prob = _Problem(REST, np.arange(T), bp, go, tr, obs, np.full((T, 2), 0.9), LegRefitConfig())
    x = prob.x0 + rng.normal(0, 0.05, prob.x0.shape)
    S = prob.sparsity().toarray().astype(bool)
    r0 = prob.residuals(x)
    assert S.shape == (len(r0), len(x))
    for j in range(len(x)):
        dx = np.zeros_like(x)
        dx[j] = 1e-6
        changed = np.abs(prob.residuals(x + dx) - r0) > 1e-10
        assert not (changed & ~S[:, j]).any(), f"variable {j} reaches residuals the sparsity leaves out"


def test_refit_stops_the_skate_and_keeps_the_keypoints(scene):
    s = scene
    cfg = LegRefitConfig()
    free = refit_legs(REST, s["frames"], s["noisy"], s["go"], s["tr_noisy"], s["obs"], None, cfg)
    held = refit_legs(REST, s["frames"], s["noisy"], s["go"], s["tr_noisy"], s["obs"], s["p_contact"], cfg)
    R = axis_angle_to_matrix(np.concatenate([s["go"][:, None], held.body_pose], axis=1))
    J = fk_joints_batch(REST, R, held.transl)
    Jf = fk_joints_batch(REST, axis_angle_to_matrix(np.concatenate([s["go"][:, None], free.body_pose], axis=1)),
                         free.transl)
    skate_in = held.stats["skate_m_before"]
    skate_free = skate_per_frame(Jf, s["frames"], s["p_contact"])
    skate_out = skate_per_frame(J, s["frames"], s["p_contact"])
    assert skate_in > 0.02                                    # the wobbling fit slides its planted feet
    assert skate_out < 0.01                                   # under a centimetre per frame after the refit
    assert skate_out < 0.5 * skate_free                       # and the contact terms, not the keypoints, did it
    assert held.stats["reproj_px_after"] <= 1.1 * free.stats["reproj_px_after"] + 0.5
    assert held.stats["reproj_px_after"] < held.stats["reproj_px_before"]
    planted = s["stance"]
    az = J[:, list(ANKLES), 2]
    assert np.abs(az[planted] - 0.08).max() < 0.03
    assert held.stats["min_ankle_z"] > 0.05
    # closer to the truth than the fit it started from
    err_in = np.linalg.norm(fk_joints_batch(REST, axis_angle_to_matrix(
        np.concatenate([s["go"][:, None], s["noisy"]], axis=1)), s["tr_noisy"])[:, list(ANKLES)] - s["J"][:, list(ANKLES)], axis=-1)
    err_out = np.linalg.norm(J[:, list(ANKLES)] - s["J"][:, list(ANKLES)], axis=-1)
    assert err_out.mean() < 0.5 * err_in.mean()


def test_upper_body_and_orientation_are_kept(scene):
    s = scene
    out = refit_legs(REST, s["frames"], s["noisy"], s["go"], s["tr_noisy"], s["obs"], s["p_contact"])
    moved = np.ones(21, bool)
    moved[[0, 1, 3, 4]] = False
    np.testing.assert_array_equal(out.body_pose[:, moved], s["noisy"][:, moved])
    assert np.abs(out.transl - s["tr_noisy"]).max() < 0.15


def test_a_wild_keypoint_does_not_drag_the_leg(scene):
    s = scene
    obs = s["obs"]
    uv = obs.uv.copy()
    uv[10, 0, 4] += 250.0                                     # left knee 250 px off in one frame
    bad = LegObservations(K=obs.K, R=obs.R, t=obs.t, uv=uv, conf=np.maximum(obs.conf, 0.0))
    bad.conf[10, 0, 4] = 0.9
    out = refit_legs(REST, s["frames"], s["noisy"], s["go"], s["tr_noisy"], bad, s["p_contact"])
    J = fk_joints_batch(REST, axis_angle_to_matrix(np.concatenate([s["go"][:, None], out.body_pose], axis=1)),
                        out.transl)
    assert np.linalg.norm(J[10, 4] - s["J"][10, 4]) < 0.08


def test_a_gap_in_the_records_cuts_the_skate_term():
    cfg = LegRefitConfig(max_gap=4)
    T = 4
    frames = np.array([0, 2, 20, 22])
    bp = np.zeros((T, 21, 3))
    go = np.tile(GO, (T, 1))
    tr = np.c_[np.zeros(T), np.zeros(T), np.full(T, PELVIS_Z)]
    K, R, t = look_at([30.0, 0, 12.0], [0, 0, 0.8])
    obs = LegObservations(K=np.tile(K, (T, 1, 1, 1)), R=np.tile(R, (T, 1, 1, 1)), t=np.tile(t, (T, 1, 1)),
                          uv=np.zeros((T, 1, 22, 2)), conf=np.zeros((T, 1, 22)))
    prob = _Problem(REST, frames, bp, go, tr, obs, np.full((T, 2), 0.9), cfg)
    assert prob.skate_w[1].sum() == 0 and prob.skate_w[0].sum() > 0
    assert prob.smooth_ok.tolist() == [0.0, 0.0]


def test_observations_follow_the_endzone_offset_and_drop_uncalibrated_frames():
    import pandas as pd

    from nfl_gsplat.calibration.cameras_io import CameraTrack
    from nfl_gsplat.pose.leg_refit import contact_matrix, keypoint_lookup, observations_for

    K, R, t = look_at([30.0, 0, 12.0], [0, 0, 0.8])
    n = 20
    conf = np.ones(n)
    conf[7] = 0.0                                             # endzone clip frame 7 not calibrated
    tracks = {"sideline": CameraTrack(K=np.tile(K, (n, 1, 1)), R=np.tile(R, (n, 1, 1)), t=np.tile(t, (n, 1)),
                                      conf=np.ones(n), width=1920, height=1080),
              "endzone": CameraTrack(K=np.tile(K, (n, 1, 1)), R=np.tile(R, (n, 1, 1)), t=np.tile(t, (n, 1)),
                                     conf=conf, width=1920, height=1080)}
    rows = []
    for cam, fr in (("sideline", 2), ("endzone", 5), ("endzone", 7)):
        for j in range(17):
            rows.append({"cam": cam, "global_player_id": 9, "joint": j, "frame": fr, "x": 100.0 + j, "y": 50.0,
                         "conf": 0.9})
    kp = keypoint_lookup(pd.DataFrame(rows))
    obs = observations_for(9, [2, 4], kp, tracks, {"sideline": 0, "endzone": 3})
    assert obs.conf.shape == (2, 2, 22)
    assert obs.conf[0, 0, 4] == pytest.approx(0.9)            # sideline frame 2: left knee (COCO 13)
    assert obs.uv[0, 0, 4, 0] == pytest.approx(113.0)
    assert obs.conf[0, 1, 4] == pytest.approx(0.9)            # timeline 2 = endzone clip 5
    assert obs.conf[1, 1].sum() == 0                          # timeline 4 = endzone clip 7: no calibration
    assert obs.conf[1, 0].sum() == 0                          # no sideline keypoints at frame 4
    c = pd.DataFrame({"pid": [9, 9, 9, 3], "frame": [2, 2, 4, 2], "foot": ["L", "R", "R", "L"],
                      "p_contact": [0.9, 0.2, 0.7, 1.0]})
    np.testing.assert_allclose(contact_matrix(c, 9, [2, 4, 6]), [[0.9, 0.2], [0.0, 0.7], [0.0, 0.0]])
