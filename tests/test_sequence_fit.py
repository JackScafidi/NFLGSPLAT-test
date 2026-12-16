"""pose.sequence_fit (the whole-play body fit) and scripts/05z_fit_sequence.py, on the synthetic
two-camera play of tests/synth_play.py (known ground truth)."""
from __future__ import annotations

import importlib.util
import pickle
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")

from nfl_gsplat.pose.forward_kinematics import axis_angle_to_matrix  # noqa: E402
from nfl_gsplat.pose.sequence_fit import (FOOT_POINTS, Hinge, PlayerSequence, SequenceFitConfig,  # noqa: E402
                                          _Batch, _interp_matrix, feet_lookup, fit_sequences,
                                          fk_torch, foot_observations, interpolate_init, rodrigues)
from tests.synth_play import baseline_fit, make_synthetic_play, metrics, pose_world  # noqa: E402

# The synthetic arms bend about x, not about the SMPL-X elbow axis, so the tests keep only the knee hinges.
KNEES = (Hinge(3, 0, 1.0), Hinge(4, 0, 1.0))
FAST = SequenceFitConfig(hinges=KNEES, stage1_steps=5, stage2_steps=12, multires_levels=4)

ROOT = Path(__file__).resolve().parents[1]


def _load_05z():
    spec = importlib.util.spec_from_file_location("fit_sequence_05z", ROOT / "scripts" / "05z_fit_sequence.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seq(play, p, bp, go, tr, *, feet=True, contacts=True, p_contact=None):
    return PlayerSequence(
        frames=play.frames, rest=play.rest[p], body_pose=bp, global_orient=go, transl=tr,
        K=play.K, R=play.R, t=play.t, uv=play.uv[p], conf=play.conf[p], foot_rest=play.foot_rest[p],
        uv_feet=play.uv_feet[p] if feet else None, conf_feet=play.conf_feet[p] if feet else None,
        p_contact=(play.p_contact[p] if p_contact is None else p_contact) if contacts else None)


def _noisy_init(play, p, rng, *, pose_rad=0.15, transl_m=0.08):
    """Ground truth with per-frame noise: what a jittery per-frame fit hands the whole-play fit."""
    T = play.n_frames
    bp = play.body_pose[p] + rng.normal(0, pose_rad, (T, 21, 3))
    go = play.global_orient[p] + rng.normal(0, 0.05, (T, 3))
    tr = play.transl[p] + rng.normal(0, transl_m, (T, 3))
    return bp, go, tr


@pytest.fixture(scope="module")
def play():
    return make_synthetic_play(seed=1, n_players=1, T=48)


# ---- kinematics ------------------------------------------------------------------------------

def test_rodrigues_matches_numpy_and_has_finite_gradient_at_zero():
    rng = np.random.default_rng(0)
    aa = rng.normal(0, 1.0, (50, 3))
    aa[0] = 0.0
    aa[1] = [1e-6, 0, 0]
    got = rodrigues(torch.tensor(aa)).numpy()
    assert np.allclose(got, axis_angle_to_matrix(aa), atol=1e-9)
    x = torch.zeros(4, 3, dtype=torch.float64, requires_grad=True)
    rodrigues(x).sum().backward()
    assert torch.isfinite(x.grad).all()


def test_fk_torch_matches_the_synthetic_play_forward_kinematics(play):
    J, F = pose_world(play.rest[0], play.foot_rest[0], play.body_pose[0], play.global_orient[0], play.transl[0])
    aa = np.concatenate([play.global_orient[0][:, None], play.body_pose[0]], 1)
    Jt, Ft = fk_torch(torch.tensor(play.rest[0]), rodrigues(torch.tensor(aa)), torch.tensor(play.transl[0]),
                      torch.tensor(play.foot_rest[0]))
    assert np.allclose(Jt.numpy(), J, atol=1e-9)
    assert np.allclose(Ft.numpy(), F, atol=1e-9)
    assert np.allclose(Jt.numpy(), play.joints[0], atol=1e-6)


def test_interp_matrix_is_a_partition_of_unity_exact_at_nodes():
    M = _interp_matrix(11, 4)
    assert M.shape == (11, 4)                      # nodes at 0, 4, 8, 12
    assert np.allclose(M.sum(1), 1.0)
    assert np.allclose(M[[0, 4, 8], [0, 1, 2]], 1.0)
    assert np.allclose(M[2, :2], [0.5, 0.5])
    assert np.array_equal(_interp_matrix(5, 1), np.eye(5))


# ---- inputs ----------------------------------------------------------------------------------

def test_interpolate_init_keeps_records_fills_gaps_and_holds_the_ends():
    fi = np.array([10, 14])
    bp = np.zeros((2, 21, 3))
    bp[1, 3, 0] = 0.4
    go = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.8]])
    tr = np.array([[0.0, 0.0, 1.0], [4.0, 0.0, 1.0]])
    fo = [8, 10, 12, 14, 16]
    obp, ogo, otr = interpolate_init(fo, fi, bp, go, tr)
    assert np.allclose(otr[:, 0], [0, 0, 2, 4, 4])
    assert np.isclose(obp[2, 3, 0], 0.2)
    assert np.allclose(ogo[2], [0, 0, 0.4], atol=1e-9)       # slerp halfway about one axis
    assert np.allclose(ogo[1], go[0]) and np.allclose(ogo[3], go[1])
    assert np.allclose(ogo[0], go[0]) and np.allclose(ogo[4], go[1])


def test_feet_lookup_and_foot_observations_map_frames_through_the_clip_offset(play):
    tracks = play.camera_tracks()
    rows = []
    for k, (wb, _n, _p) in enumerate(FOOT_POINTS):
        rows.append({"cam": "sideline", "global_player_id": 7, "joint": wb, "frame": 5,
                     "x": 100.0 + k, "y": 200.0, "conf": 0.9})
        rows.append({"cam": "endzone", "global_player_id": 7, "joint": wb, "frame": 5 + 3,
                     "x": 300.0 + k, "y": 400.0, "conf": 0.2 if k == 0 else 0.8})
    rows.append({"cam": "sideline", "global_player_id": 7, "joint": 5, "frame": 5, "x": 1, "y": 1, "conf": 1})
    feet = feet_lookup(pd.DataFrame(rows))
    assert set(feet) == {("sideline", 7, 5), ("endzone", 7, 8)}
    uv, conf = foot_observations(7, [4, 5], feet, tracks, {"sideline": 0, "endzone": 3}, min_conf=0.3)
    assert uv.shape == (2, 2, 6, 2) and conf.shape == (2, 2, 6)
    assert conf[0].sum() == 0
    assert np.allclose(uv[1, 0, :, 0], 100 + np.arange(6))
    assert conf[1, 1, 0] == 0 and np.allclose(uv[1, 1, 1:, 0], 301 + np.arange(5))


# ---- the problem -----------------------------------------------------------------------------

def test_gaps_longer_than_max_gap_cut_smoothness_and_slide(play):
    fr = np.array([0, 1, 2, 3, 20, 21, 22])
    sel = list(fr)
    s = PlayerSequence(frames=fr, rest=play.rest[0], body_pose=play.body_pose[0][sel],
                       global_orient=play.global_orient[0][sel], transl=play.transl[0][sel],
                       K=play.K[sel], R=play.R[sel], t=play.t[sel], uv=play.uv[0][sel], conf=play.conf[0][sel],
                       p_contact=np.ones((7, 2)))
    b = _Batch([s], replace(FAST, max_gap=4))
    link = b.link.numpy()[0] if hasattr(b, "link") else None
    assert link is not None and link.tolist() == [True, True, True, False, True, True]
    tri = b.tri.numpy()[0]
    assert tri.tolist() == [True, True, False, False, True]


def test_bad_inputs_fail_loudly(play):
    s = _seq(play, 0, play.body_pose[0], play.global_orient[0], play.transl[0])
    with pytest.raises(ValueError, match="increasing"):
        fit_sequences([replace(s, frames=play.frames[::-1].copy())], FAST)
    bad = s.transl.copy()
    bad[3, 2] = np.nan
    with pytest.raises(ValueError, match="non-finite transl"):
        fit_sequences([replace(s, transl=bad)], FAST)
    with pytest.raises(ValueError, match="at least one record"):
        fit_sequences([replace(s, frames=s.frames[:0])], FAST)


def test_fit_from_a_noisy_start_beats_it_on_error_slide_jitter_and_ground(play):
    rng = np.random.default_rng(3)
    bp, go, tr = _noisy_init(play, 0, rng)
    J0, F0 = pose_world(play.rest[0], play.foot_rest[0], bp, go, tr)
    before = metrics(play, J0[None], F0[None])
    res = fit_sequences([_seq(play, 0, bp, go, tr)], FAST)[0]
    after = metrics(play, res.joints[None], res.feet[None])
    assert after["mpjpe_m"] < 0.6 * before["mpjpe_m"]
    assert after["mpjpe_legs_m"] < 0.06
    assert after["skate_cm_per_frame"] < 0.5 * before["skate_cm_per_frame"]
    assert after["jitter_excess"] < 0.2 * before["jitter_excess"]
    assert after["min_ankle_z"] > 0.04
    st = res.stats
    assert st["reproj_px_after"] < st["reproj_px_before"]
    assert st["skate_cm_per_frame_after"] < st["skate_cm_per_frame_before"]
    assert st["accel_ms2_after"] < st["accel_ms2_before"]
    assert res.body_pose.shape == (48, 21, 3) and res.global_orient.shape == (48, 3)
    J1, _ = pose_world(play.rest[0], play.foot_rest[0], res.body_pose, res.global_orient, res.transl)
    assert np.allclose(J1, res.joints, atol=1e-6)          # the returned parameters reproduce the joints


def test_robust_contacts_survive_wrong_planted_labels(play):
    """Label both feet planted on every frame (half of them swing): the robust contact terms let the
    film win where the labels are wrong; quadratic ones drag the swinging ankles down."""
    rng = np.random.default_rng(4)
    bp, go, tr = _noisy_init(play, 0, rng)
    wrong = np.ones((play.n_frames, 2))
    err = {}
    for rho in (FAST.contact_rho, 1e3):
        cfg = replace(FAST, contact_rho=rho)
        r = fit_sequences([_seq(play, 0, bp, go, tr, p_contact=wrong)], cfg)[0]
        err[rho] = metrics(play, r.joints[None], r.feet[None])["ankle_err_m"]
    assert err[FAST.contact_rho] < 0.75 * err[1e3]


def test_two_players_in_one_batch_match_their_separate_fits():
    play2 = make_synthetic_play(seed=2, n_players=2, T=24)
    rng = np.random.default_rng(5)
    seqs = []
    for p in range(2):
        bp, go, tr = _noisy_init(play2, p, rng)
        seqs.append(_seq(play2, p, bp, go, tr))
    seqs[1] = replace(seqs[1], frames=seqs[1].frames[:18].copy(), **{
        k: getattr(seqs[1], k)[:18].copy() for k in ("body_pose", "global_orient", "transl", "K", "R", "t", "uv",
                                                       "conf", "uv_feet", "conf_feet", "p_contact")})
    cfg = replace(FAST, stage2_steps=8)
    solo = [fit_sequences([s], cfg)[0] for s in seqs]
    both = fit_sequences(seqs, replace(cfg, players_per_batch=2))
    for a, b in zip(solo, both):
        assert b.joints.shape == a.joints.shape
        assert np.sqrt(((a.joints - b.joints) ** 2).sum(-1)).mean() < 0.02


# ---- the stage -------------------------------------------------------------------------------

def test_05z_reads_the_frame_rate_from_cameras_npz(tmp_path):
    m = _load_05z()
    np.savez(tmp_path / "a.npz", fps=np.array(29.97))
    np.savez(tmp_path / "b.npz", K=np.eye(3))
    assert m.camera_fps(tmp_path / "a.npz") == 29.97
    assert m.camera_fps(tmp_path / "b.npz") == 59.94


def test_the_identity_level_adds_its_variable_directly():
    cfg = SequenceFitConfig(multires_levels=3)
    T = 7
    M = [None] + [torch.as_tensor(_interp_matrix(T, 2 ** lvl)) for lvl in range(1, cfg.multires_levels)]
    vs = [torch.randn(2, M[i].shape[1] if M[i] is not None else T, 3, dtype=torch.float64) for i in range(3)]
    dense = sum(torch.einsum("tn,bn...->bt...", torch.as_tensor(_interp_matrix(T, 2 ** i)), v)
                for i, v in enumerate(vs))
    fake = type("F", (), {"M": M})()
    assert torch.allclose(_Batch._expand(fake, vs), dense)


def test_05z_player_frames_and_cache_round_trip(tmp_path):
    m = _load_05z()
    assert m.player_frames([10, 14, 20], 2, lambda f: f % 4 == 0) == [10, 12, 14, 16, 20]
    assert m.default_keypoints(tmp_path) == tmp_path / "keypoints_2d.parquet"
    (tmp_path / "keypoints_2d_ft2.parquet").write_bytes(b"")
    assert m.default_keypoints(tmp_path) == tmp_path / "keypoints_2d_ft2.parquet"
    blob = {"cam": "fused", "world": True, "appearance_cam": "sideline", "stride": 2,
            "frames": {10: {3: {"betas": np.zeros(10, np.float32), "body_pose": np.zeros(63, np.float32),
                                "global_orient": np.zeros(3, np.float32), "transl": np.zeros(3, np.float32)},
                            4: {"betas": np.ones(10, np.float32), "body_pose": np.ones(63, np.float32),
                                "global_orient": np.ones(3, np.float32), "transl": np.ones(3, np.float32)}}}}
    T = 2
    fitted = {3: (np.array([10, 11]), np.full(10, 0.5), np.full((T, 21, 3), 0.1), np.full((T, 3), 0.2),
                  np.full((T, 3), 0.3))}
    out = m.build_blob(blob, fitted, {"source": "test"})
    path = tmp_path / "poses_refit_seq.json"
    m.write_atomic(out, path)
    assert not path.with_suffix(".json.tmp").exists()
    with open(path, "rb") as fh:
        back = pickle.load(fh)
    assert back["world"] is True and back["cam"] == "fused" and back["sequence"] == {"source": "test"}
    assert sorted(back["frames"]) == [10, 11]
    r = back["frames"][11][3]
    assert r["body_pose"].dtype == np.float32 and r["body_pose"].shape == (63,)
    assert np.allclose(r["transl"], 0.3) and np.allclose(r["betas"], 0.5)
    assert np.allclose(back["frames"][10][4]["transl"], 1.0)       # an unfitted player keeps its record
    assert np.allclose(blob["frames"][10][3]["transl"], 0.0)       # the input is not modified


@pytest.mark.slow
def test_against_the_current_per_frame_pipeline_on_the_synthetic_play():
    """The before/after the write-up reports: the per-frame baseline (fuse_smplx-style fit on
    triangulated points) against the whole-play fit started from it."""
    p3 = make_synthetic_play(seed=0, n_players=2, T=64)
    base = baseline_fit(p3, workers=1)
    seqs = []
    for p in range(p3.n_players):
        v = base["valid"][p]
        bp, go, tr = interpolate_init(p3.frames, p3.frames[v], base["body_pose"][p][v],
                                      base["global_orient"][p][v], base["transl"][p][v])
        seqs.append(_seq(p3, p, bp, go, tr))
    res = fit_sequences(seqs, SequenceFitConfig(hinges=KNEES))
    before = metrics(p3, base["joints"])
    after = metrics(p3, np.stack([r.joints for r in res]), np.stack([r.feet for r in res]))
    assert after["valid_frac"] == 1.0
    assert after["mpjpe_m"] < 0.7 * before["mpjpe_m"]
    assert after["mpjpe_legs_m"] < 0.6 * before["mpjpe_legs_m"]
    assert after["skate_cm_per_frame"] < 0.2 * before["skate_cm_per_frame"]
    assert after["jitter_excess"] < 0.1 * before["jitter_excess"]
    assert after["min_ankle_z"] > 0.04


def _write_play_dir(d: Path, play, init, keep):
    """A play directory for 05z from the synthetic play: cameras, COCO and foot keypoint tables, 05w's
    contacts, clip_offset.json, a per-frame pose cache at ``keep`` frames, and a stand-in SMPL-X model
    whose joints and foot vertices sit at the synthetic rest skeleton."""
    from nfl_gsplat.calibration.cameras_io import write_camera_track
    from nfl_gsplat.pose.coco import COCO_TO_SMPLX
    from nfl_gsplat.pose.sequence_fit import SMPLX_FOOT_VERTICES

    write_camera_track(d / "cameras.npz", play.camera_tracks(), fps=play.fps)
    (d / "clip_offset.json").write_text('{"offset": 0}')
    rows, frows, crows = [], [], []
    p, pid = 0, 7
    for t in range(play.n_frames):
        for v, cam in enumerate(play.cams):
            for k, s in list(COCO_TO_SMPLX.items()) + [(c, 15) for c in range(5)]:
                if play.conf[p, t, v, s] > 0:
                    x, y = play.uv[p, t, v, s]
                    rows.append((cam, pid, k, t, x, y, play.conf[p, t, v, s]))
            for k, (wb, _n, _par) in enumerate(FOOT_POINTS):
                if play.conf_feet[p, t, v, k] > 0:
                    x, y = play.uv_feet[p, t, v, k]
                    frows.append((cam, pid, wb, t, x, y, play.conf_feet[p, t, v, k]))
        for side, foot in enumerate("LR"):
            pc = play.p_contact[p, t, side]
            crows.append((pid, t, foot, pc, pc > 0.5, 2))
    cols = ["cam", "global_player_id", "joint", "frame", "x", "y", "conf"]
    pd.DataFrame(rows, columns=cols).to_parquet(d / "keypoints_2d.parquet")
    pd.DataFrame(frows, columns=cols).to_parquet(d / "keypoints_2d_feet.parquet")
    pd.DataFrame(crows, columns=["pid", "frame", "foot", "p_contact", "contact", "n_obs"]).to_parquet(
        d / "contacts.parquet")
    bp, go, tr = init
    blob = {"cam": "fused", "world": True, "appearance_cam": "sideline", "stride": 1,
            "frames": {int(t): {pid: {"betas": np.zeros(10, np.float32),
                                      "body_pose": bp[t].reshape(-1).astype(np.float32),
                                      "global_orient": go[t].astype(np.float32),
                                      "transl": tr[t].astype(np.float32)}} for t in keep}}
    with open(d / "poses_refit.json", "wb") as fh:
        pickle.dump(blob, fh)
    nv = max(SMPLX_FOOT_VERTICES) + 1
    v = np.zeros((nv, 3))
    v[:22] = play.rest[p]
    v[list(SMPLX_FOOT_VERTICES)] = play.foot_rest[p]
    Jr = np.zeros((22, nv))
    Jr[np.arange(22), np.arange(22)] = 1.0
    (d / "models" / "smplx").mkdir(parents=True)
    np.savez(d / "models" / "smplx" / "SMPLX_NEUTRAL.npz", v_template=v, J_regressor=Jr,
             shapedirs=np.zeros((nv, 3, 10)))
    return pid


def test_05z_end_to_end_on_a_synthetic_play_dir(tmp_path, monkeypatch, play):
    """05z reads a play directory, refills the frames the per-frame cache dropped and writes a cache
    whose poses are closer to the truth than the cache it started from."""
    m = _load_05z()
    rng = np.random.default_rng(6)
    init = _noisy_init(play, 0, rng)
    keep = [t for t in range(play.n_frames) if t % 7 != 3]          # the per-frame fit dropped some frames
    pid = _write_play_dir(tmp_path, play, init, keep)
    monkeypatch.setattr("sys.argv", ["05z", "--play-dir", str(tmp_path), "--body-models",
                                     str(tmp_path / "models"), "--steps", "12"])
    m.main()
    with open(tmp_path / "poses_refit_seq.json", "rb") as fh:
        out = pickle.load(fh)
    assert out["world"] is True and out["sequence"]["feet"] and out["sequence"]["contacts"]
    assert sorted(out["frames"]) == list(range(play.n_frames))      # dropped frames are back
    recs = [out["frames"][t][pid] for t in range(play.n_frames)]
    J1, _ = pose_world(play.rest[0], play.foot_rest[0], np.stack([r["body_pose"].reshape(21, 3) for r in recs]),
                       np.stack([r["global_orient"] for r in recs]), np.stack([r["transl"] for r in recs]))
    J0, _ = pose_world(play.rest[0], play.foot_rest[0], *init)
    err1 = np.linalg.norm(J1 - play.joints[0], axis=-1).mean()
    err0 = np.linalg.norm(J0[keep] - play.joints[0][keep], axis=-1).mean()
    assert err1 < 0.6 * err0
