"""scripts/08zc_joint_cameras.py: measures, then writes only a joint solve that beats what it corrects.

A synthetic play: two tripod cameras (sideline and endzone) panning slowly with per-frame rotation
noise, eight players running in all directions and four standing; the endzone clip sits at
sideline frame + TRUE_DELTA. Each view's ankle keypoints are the true feet projected through that
view's noisy camera, plus pixel noise."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack, load_camera_track, write_camera_track
from nfl_gsplat.calibration.joint_sync import ANKLE_Z_M
from nfl_gsplat.calibration.ptz_path import project
from nfl_gsplat.calibration.track_interp import _so3_exp
from nfl_gsplat.errors import SetupError
from nfl_gsplat.pose.clip_offset import write_clip_offset

FPS = 59.94
T = 90
TRUE_DELTA = -3.4                         # endzone time = sideline frame + delta


def _load():
    spec = importlib.util.spec_from_file_location(
        "joint_cameras", Path(__file__).resolve().parents[1] / "scripts" / "08zc_joint_cameras.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def look_at(centre, target):
    fwd = (target - centre) / np.linalg.norm(target - centre)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(fwd, right), fwd])


def noisy_track(centre, f0, seed, rot_deg=0.01):
    rng = np.random.default_rng(seed)
    centre = np.asarray(centre, float)
    R = np.stack([look_at(centre, np.array([0.06 * i, np.sin(i / 30.0), 0.0])) for i in range(T)])
    R = _so3_exp(np.radians(rot_deg) * rng.standard_normal((T, 3))) @ R
    f = f0 * np.exp(0.002 * np.arange(T))
    K = np.zeros((T, 3, 3))
    K[:, 0, 0], K[:, 1, 1], K[:, 0, 2], K[:, 1, 2], K[:, 2, 2] = f, f, 960.0, 540.0, 1.0
    return CameraTrack(K=K, R=R, t=-R @ centre, conf=np.ones(T), width=1920, height=1080)


def feet(s: float) -> np.ndarray:
    """[12, 3] the true ankle midpoints at sideline time ``s``: 8 runners at 7 m/s, 4 standing."""
    rng = np.random.default_rng(5)
    xy0 = rng.uniform(-8, 8, (12, 2))
    ang = rng.uniform(0, 2 * np.pi, 12)
    v = 7.0 * np.c_[np.cos(ang), np.sin(ang)]
    v[8:] = 0.0
    return np.c_[xy0 + v * (s - 45) / FPS, np.full(12, ANKLE_Z_M)]


def keypoints(tracks, noise_px=1.0, seed=3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for cam, tr in tracks.items():
        C = -np.einsum("nji,nj->ni", tr.R, tr.t)
        for fr in range(T):
            X = feet(fr if cam == "sideline" else fr - TRUE_DELTA)
            for joint, side in ((15, -0.12), (16, 0.12)):       # the two ankles either side of the midpoint
                Xj = X.copy()
                Xj[:, 1 if cam == "sideline" else 0] += side
                uv, _ = project(Xj[None], tr.R[fr][None], C[fr], tr.K[fr, 0, 0][None], np.ones(1),
                                np.full(1, 960.0), np.full(1, 540.0))
                uv = uv[0] + noise_px * rng.standard_normal((len(X), 2))
                rows += [dict(cam=cam, frame=fr, global_player_id=pid, joint=joint, x=u, y=v, conf=0.9)
                         for pid, (u, v) in enumerate(uv)]
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def scene():
    tracks = {"sideline": noisy_track((0.0, -75.0, 22.0), 3000.0, seed=0),
              "endzone": noisy_track((88.0, 0.6, 21.0), 4000.0, seed=1),
              "skycam": noisy_track((0.0, -40.0, 40.0), 2000.0, seed=2)}
    return tracks, keypoints({c: tracks[c] for c in ("sideline", "endzone")})


@pytest.fixture
def play(tmp_path, scene):
    tracks, kdf = scene
    write_camera_track(tmp_path / "cameras.npz", tracks, fps=FPS)
    kdf.to_parquet(tmp_path / "keypoints_2d.parquet")
    write_clip_offset(tmp_path, -3, fps=FPS, speed_min=3.0, curve={"-3": [0.2, 400]}, offset_frames=-3.1,
                      offset_frames_interval=[-3.3, -2.9], subframe_refused=None)
    return tmp_path, tracks


def _bytes(P):
    return (P / "cameras.npz").read_bytes(), (P / "clip_offset.json").read_bytes()


def test_dry_run_measures_and_writes_nothing(play, capsys):
    P, _ = play
    before = _bytes(P)
    assert _load().main(["--play-dir", str(P)]) == 0
    out = capsys.readouterr().out
    assert "offset before (clip_offset.json): -3 frames, sub-frame -3.100" in out
    assert "offset after" in out and "joint sideline:" in out and "joint endzone:" in out and "dry run" in out
    assert _bytes(P) == before and not (P / "cameras_before_joint.npz").exists()


def test_a_slide_over_the_ceiling_is_refused_and_nothing_changes(play, capsys):
    P, _ = play
    before = _bytes(P)
    assert _load().main(["--play-dir", str(P), "--apply", "--max-slide-px", "0.01"]) == 2
    out = capsys.readouterr().out
    assert "REFUSED" in out and "median ground slide" in out
    assert _bytes(P) == before and not (P / "cameras_before_joint.npz").exists()


def test_a_solve_with_too_few_pairs_is_refused_and_nothing_changes(play, capsys):
    P, _ = play
    before = _bytes(P)
    assert _load().main(["--play-dir", str(P), "--apply", "--min-pairs", "100000"]) == 2
    assert "REFUSED: the joint solve found no answer" in capsys.readouterr().out
    assert _bytes(P) == before and not (P / "cameras_before_joint.npz").exists()


def test_apply_writes_cameras_backup_and_offset_keeping_the_rest(play, capsys):
    P, tracks = play
    cams_before, _ = _bytes(P)
    assert _load().main(["--play-dir", str(P), "--apply"]) == 0
    assert "rewritten cameras.npz" in capsys.readouterr().out
    assert (P / "cameras_before_joint.npz").read_bytes() == cams_before
    new = load_camera_track(P / "cameras.npz")
    assert float(np.load(P / "cameras.npz")["fps"]) == pytest.approx(FPS)
    assert np.array_equal(new["skycam"].R, tracks["skycam"].R)          # a camera not solved comes back as it was
    for cam in ("sideline", "endzone"):
        assert not np.allclose(new[cam].R, tracks[cam].R)
    assert not list(P.glob("*.tmp*"))
    doc = json.loads((P / "clip_offset.json").read_text())
    assert doc["offset_frames"] == pytest.approx(TRUE_DELTA, abs=0.1)
    assert doc["offset"] == -3 and doc["offset_frames_method"] == "joint"
    lo, hi = doc["offset_frames_interval"]
    assert lo <= doc["offset_frames"] <= hi and hi - lo < 0.5
    assert doc["curve"] == {"-3": [0.2, 400]} and doc["speed_min"] == 3.0 and doc["fps"] == pytest.approx(FPS)
    assert doc["joint"]["offset_frames_before"] == pytest.approx(-3.1) and doc["joint"]["offset_before"] == -3
    assert doc["joint"]["holdout_players"] >= 1 and doc["joint"]["holdout_pairs"] > 0
    assert doc["joint"]["holdout_transfer_px_after"] < doc["joint"]["holdout_transfer_px_before"]
    # a second apply keeps the first backup, the one true original
    assert _load().main(["--play-dir", str(P), "--apply"]) in (0, 2)
    assert (P / "cameras_before_joint.npz").read_bytes() == cams_before


def test_whole_frame_start_when_05o_refused_the_sub_frame(play, capsys):
    P, _ = play
    write_clip_offset(P, -3, fps=FPS, offset_frames=None, subframe_refused="too few pairs")
    assert _load().main(["--play-dir", str(P)]) == 0
    out = capsys.readouterr().out
    assert "sub-frame none (05o refused it: too few pairs)" in out
    assert "start from clip_offset.json whole-frame offset" in out


def test_no_clip_offset_scans_then_apply_writes_a_new_file(play, capsys):
    P, _ = play
    (P / "clip_offset.json").unlink()
    assert _load().main(["--play-dir", str(P), "--apply"]) == 0
    out = capsys.readouterr().out
    assert "offset before: none" in out and "scan best -3" in out
    doc = json.loads((P / "clip_offset.json").read_text())
    assert doc["offset"] == -3 and doc["offset_frames"] == pytest.approx(TRUE_DELTA, abs=0.1)
    assert doc["fps"] == pytest.approx(FPS) and doc["joint"]["offset_before"] is None


def test_missing_inputs_fail_loudly(play):
    P, tracks = play
    mod = _load()
    d = dict(np.load(P / "cameras.npz"))
    np.savez(P / "cameras.npz", **{**d, "sideline_dist": np.zeros(5)})
    with pytest.raises(SetupError, match="sideline_dist"):
        mod.main(["--play-dir", str(P), "--apply"])
    write_camera_track(P / "cameras.npz", {"sideline": tracks["sideline"]}, fps=FPS)
    with pytest.raises(SetupError, match="no camera"):
        mod.main(["--play-dir", str(P)])
    write_camera_track(P / "cameras.npz", tracks, fps=FPS)
    (P / "keypoints_2d.parquet").unlink()
    with pytest.raises(SetupError, match="05m"):
        mod.main(["--play-dir", str(P)])
    (P / "cameras.npz").unlink()
    with pytest.raises(SetupError, match="cameras.npz not found"):
        mod.main(["--play-dir", str(P)])
