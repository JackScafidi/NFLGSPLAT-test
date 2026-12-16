"""scripts/08zb_smooth_cameras.py: measures, then writes only a smoothing that beats the solve."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack, load_camera_track, write_camera_track
from nfl_gsplat.calibration.ptz_path import _centres
from nfl_gsplat.calibration.track_interp import _so3_exp
from nfl_gsplat.errors import SetupError


def _load():
    spec = importlib.util.spec_from_file_location(
        "smooth_cameras", Path(__file__).resolve().parents[1] / "scripts" / "08zb_smooth_cameras.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def look_at(centre, target):
    fwd = (target - centre) / np.linalg.norm(target - centre)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(fwd, right), fwd])


def noisy_track(centre, f0, n=80, seed=0, rot_deg=0.02):
    rng = np.random.default_rng(seed)
    centre = np.asarray(centre, float)
    R = np.stack([look_at(centre, np.array([-20.0 + 0.12 * i, 3.0 * np.sin(i / 25.0), 0.0])) for i in range(n)])
    R = _so3_exp(np.radians(rot_deg) * rng.standard_normal((n, 3))) @ R
    f = f0 * np.exp(0.003 * np.arange(n) + 0.004 * rng.standard_normal(n))
    K = np.zeros((n, 3, 3))
    K[:, 0, 0], K[:, 1, 1], K[:, 0, 2], K[:, 1, 2], K[:, 2, 2] = f, f, 960.0, 540.0, 1.0
    return CameraTrack(K=K, R=R, t=-R @ centre, conf=np.ones(n), width=1920, height=1080)


@pytest.fixture
def play(tmp_path):
    tracks = {"sideline": noisy_track((0.0, -75.0, 22.0), 3500.0),
              "endzone": noisy_track((88.0, 0.6, 21.0), 6000.0, seed=1, rot_deg=0.015)}
    write_camera_track(tmp_path / "cameras.npz", tracks, fps=59.94)
    return tmp_path, tracks


def test_dry_run_measures_and_writes_nothing(play, capsys):
    P, _ = play
    before = (P / "cameras.npz").read_bytes()
    assert _load().main(["--play-dir", str(P)]) == 0
    out = capsys.readouterr().out
    assert "smooth sideline:" in out and "smooth endzone:" in out and "dry run" in out
    assert (P / "cameras.npz").read_bytes() == before and not (P / "cameras_before_smooth.npz").exists()


def test_apply_writes_the_smoothed_cameras_and_keeps_the_original(play, capsys):
    P, tracks = play
    before = (P / "cameras.npz").read_bytes()
    assert _load().main(["--play-dir", str(P), "--apply"]) == 0
    assert "rewritten cameras.npz" in capsys.readouterr().out
    assert (P / "cameras_before_smooth.npz").read_bytes() == before
    new = load_camera_track(P / "cameras.npz")
    assert float(np.load(P / "cameras.npz")["fps"]) == pytest.approx(59.94)
    for cam in tracks:
        C = _centres(new[cam])
        assert np.allclose(C, C[0])                              # one tripod centre
        assert not np.allclose(new[cam].R, tracks[cam].R)
    assert not list(P.glob("*.tmp*"))
    # a second apply keeps the first backup, the one true original
    assert _load().main(["--play-dir", str(P), "--apply"]) == 0
    assert (P / "cameras_before_smooth.npz").read_bytes() == before


def test_only_the_named_camera_changes(play):
    P, tracks = play
    assert _load().main(["--play-dir", str(P), "--cams", "endzone", "--apply"]) == 0
    new = load_camera_track(P / "cameras.npz")
    assert np.array_equal(new["sideline"].R, tracks["sideline"].R)
    assert not np.allclose(new["endzone"].R, tracks["endzone"].R)


def test_a_slide_over_the_ceiling_is_refused(play, capsys):
    P, _ = play
    before = (P / "cameras.npz").read_bytes()
    assert _load().main(["--play-dir", str(P), "--apply", "--max-slide-px", "0.01"]) == 2
    assert "REFUSED" in capsys.readouterr().out
    assert (P / "cameras.npz").read_bytes() == before and not (P / "cameras_before_smooth.npz").exists()


def test_missing_fps_unknown_camera_and_extra_entries_fail_loudly(play):
    P, tracks = play
    mod = _load()
    with pytest.raises(SetupError, match="no camera"):
        mod.main(["--play-dir", str(P), "--cams", "skycam"])
    d = dict(np.load(P / "cameras.npz"))
    np.savez(P / "cameras.npz", **{**d, "sideline_dist": np.zeros(5)})
    with pytest.raises(SetupError, match="sideline_dist"):
        mod.main(["--play-dir", str(P), "--apply"])
    del d["fps"]
    np.savez(P / "cameras.npz", **d)
    with pytest.raises(SetupError, match="fps"):
        mod.main(["--play-dir", str(P)])


def test_a_smoother_that_loses_on_held_out_frames_is_refused(play, capsys):
    P, _ = play
    before = (P / "cameras.npz").read_bytes()
    # a prior this stiff cannot follow the pan, so reading between neighbours predicts held-out frames better
    assert _load().main(["--play-dir", str(P), "--apply", "--rot-acc-deg", "1e-6", "--zoom-acc", "1e-8",
                         "--max-slide-px", "1000"]) == 2
    out = capsys.readouterr().out
    assert "REFUSED" in out and "held-out frames" in out
    assert (P / "cameras.npz").read_bytes() == before
