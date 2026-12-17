from __future__ import annotations

import numpy as np
import pytest

from nfl_gsplat.calibration.cameras_io import (
    CameraTrack, load_camera_track, write_camera_track,
)
from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose


def _track(T=5, W=1920, H=1080):
    K = np.stack([np.array([[2600.0 + i, 0, W / 2], [0, 2600.0 + i, H / 2], [0, 0, 1]])
                  for i in range(T)])
    R = np.stack([np.eye(3) for _ in range(T)])
    t = np.stack([np.array([0.0, 0.0, 20.0 + i]) for i in range(T)])
    conf = np.ones(T)
    return CameraTrack(K=K, R=R, t=t, conf=conf, width=W, height=H)


def test_camera_track_at_returns_frame_slice():
    tr = _track()
    intr, pose = tr.at(3)
    assert isinstance(intr, CameraIntrinsics) and isinstance(pose, CameraPose)
    assert intr.fx == 2603.0
    assert pose.t[2] == 23.0
    assert (intr.width, intr.height) == (1920, 1080)


def test_camera_track_at_refuses_out_of_range_by_default():
    from nfl_gsplat.errors import CalibrationError

    tr = _track(T=5)
    with pytest.raises(CalibrationError, match="outside the track"):
        tr.at(99)
    assert tr.at(99, strict=False)[1].t[2] == 24.0           # the old clamp, by asking for it


def test_write_load_roundtrip(tmp_path):
    tracks = {"sideline": _track(), "endzone": _track()}
    p = tmp_path / "cameras.npz"
    write_camera_track(p, tracks, fps=59.94)
    loaded = load_camera_track(p)
    assert set(loaded) == {"sideline", "endzone"}
    np.testing.assert_allclose(loaded["sideline"].K, tracks["sideline"].K)
    assert loaded["sideline"].at(0)[0].fx == 2600.0


def test_load_missing_raises(tmp_path):
    with pytest.raises(SetupError, match="cameras.npz"):
        load_camera_track(tmp_path / "nope.npz")


@pytest.mark.parametrize("frame,inside", [(-1, False), (0, True), (4, True), (5, False),
                                          (np.int64(2), True), (2.0, True), (2.5, False), (np.float64(4.0), True)])
def test_in_range(frame, inside):
    assert _track(T=5).in_range(frame) is inside


@pytest.mark.parametrize("frame", [-1, 5, 2.5, -15])
def test_strict_lookup_refuses_frames_outside_the_track(frame):
    from nfl_gsplat.errors import CalibrationError

    with pytest.raises(CalibrationError, match="outside the track"):
        _track(T=5).at(frame, strict=True)


def test_strict_lookup_returns_the_frame_inside_the_track():
    tr = _track(T=5)
    for f in (0, 4, np.int64(3)):
        assert tr.at(f, strict=True)[0].fx == 2600.0 + int(f)


@pytest.mark.parametrize("frame,expect", [(-1, 0), (0, 0), (4, 4), (5, 4)])
def test_at_clamped_is_the_old_clamp(frame, expect):
    tr = _track(T=5)
    assert tr.at_clamped(frame)[0].fx == 2600.0 + expect
    assert tr.at(frame, strict=False)[0].fx == 2600.0 + expect


def test_build_transforms_drops_frames_past_the_track(tmp_path):
    """An extracted image past the end of the solved track used to train on the last frame's pose."""
    from nfl_gsplat.field.build_transforms import build_transforms_json

    tr = _track(T=5)
    tr.conf[:] = 1.0
    frames = {"sideline": [(f, tmp_path / f"s_{f:04d}.png") for f in (0, 4, 5, 9)]}
    import json

    out = build_transforms_json({"sideline": tr}, frames, tmp_path / "transforms.json", root_dir=tmp_path,
                                seed_ply_name=None)
    files = [fr["file_path"] for fr in json.loads(out.read_text())["frames"]]
    assert files == ["s_0000.png", "s_0004.png"]


def test_rewrite_in_place_after_load(tmp_path):
    """Load, change, write back over the same file (what 05r/08d/09i do)."""
    p = tmp_path / "cameras.npz"
    write_camera_track(p, {"sideline": _track(T=5)}, fps=59.94)
    tracks = load_camera_track(p)
    tracks["endzone"] = _track(T=7)
    write_camera_track(p, tracks, fps=59.94)
    again = load_camera_track(p)
    assert set(again) == {"sideline", "endzone"} and again["endzone"].num_frames == 7
    np.testing.assert_array_equal(again["sideline"].K, _track(T=5).K)


def test_loader_closes_the_archive(tmp_path, monkeypatch):
    """An NpzFile left open blocks the atomic rename on Windows."""
    p = tmp_path / "cameras.npz"
    write_camera_track(p, {"sideline": _track()}, fps=59.94)
    opened = []
    real_load = np.load

    def spy(*a, **k):
        d = real_load(*a, **k)
        opened.append(d)
        return d

    monkeypatch.setattr(np, "load", spy)
    load_camera_track(p)
    assert opened and all(d.fid is None for d in opened)
