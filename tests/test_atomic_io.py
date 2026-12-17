"""Atomic writers (utils.io): a failure mid-write leaves the old file whole."""
from __future__ import annotations

import pickle

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack, load_camera_track, write_camera_track
from nfl_gsplat.utils import io


class Boom(Exception):
    pass


class Unpicklable:
    def __reduce__(self):
        raise Boom("refuses to pickle half way through")


def _no_temp_files(folder):
    return [p.name for p in folder.iterdir() if p.name.endswith(".tmp")] == []


def test_atomic_pickle_round_trips(tmp_path):
    path = tmp_path / "identity_resolved.pkl"
    io.atomic_pickle({"merged": {1: "a"}}, path)
    assert pickle.loads(path.read_bytes()) == {"merged": {1: "a"}}
    assert _no_temp_files(tmp_path)


def test_a_failed_pickle_leaves_the_old_file_and_no_temp(tmp_path):
    path = tmp_path / "identity_resolved.pkl"
    io.atomic_pickle({"v": 1}, path)
    before = path.read_bytes()
    with pytest.raises(Boom):
        io.atomic_pickle({"v": 2, "bad": [1, 2, Unpicklable()]}, path)
    assert path.read_bytes() == before
    assert _no_temp_files(tmp_path)


def test_a_failed_parquet_leaves_the_old_file(tmp_path):
    path = tmp_path / "tracks.parquet"
    good = pd.DataFrame({"frame": [1, 2], "track_id": [3, 4]})
    io.atomic_parquet(good, path, index=False)
    before = path.read_bytes()
    bad = pd.DataFrame({"frame": [1], "obj": [object()]})    # pyarrow cannot store a bare object
    with pytest.raises(Exception):
        io.atomic_parquet(bad, path, index=False)
    assert path.read_bytes() == before
    pd.testing.assert_frame_equal(pd.read_parquet(path), good)
    assert _no_temp_files(tmp_path)


def test_an_interrupt_mid_write_leaves_the_old_file(tmp_path):
    # Ctrl-C during a checkpoint is a BaseException, not an Exception
    path = tmp_path / "poses.json"
    io.atomic_write_text(path, "old")
    with pytest.raises(KeyboardInterrupt):
        with io.atomic_open(path, "wb") as fh:
            fh.write(b"new, half written")
            raise KeyboardInterrupt
    assert path.read_text() == "old"
    assert _no_temp_files(tmp_path)


def test_atomic_npz_keeps_the_name_and_both_formats_load(tmp_path):
    path = tmp_path / "field_offset"              # no suffix: np.savez would have added .npz
    io.atomic_npz(path, a=np.arange(3))
    assert path.exists() and not (tmp_path / "field_offset.npz").exists()
    assert np.load(path)["a"].tolist() == [0, 1, 2]
    io.atomic_npz(tmp_path / "c.npz", compressed=True, b=np.ones(2))
    assert np.load(tmp_path / "c.npz")["b"].tolist() == [1.0, 1.0]


def test_atomic_open_refuses_append_and_read_modes(tmp_path):
    for mode in ("ab", "r", "r+b"):
        with pytest.raises(ValueError):
            with io.atomic_open(tmp_path / "x", mode):
                pass


def test_write_camera_track_is_atomic_and_keeps_the_npz_suffix_rule(tmp_path, monkeypatch):
    T = 3
    tr = CameraTrack(K=np.tile(np.eye(3), (T, 1, 1)), R=np.tile(np.eye(3), (T, 1, 1)),
                     t=np.zeros((T, 3)), conf=np.ones(T), width=1920, height=1080)
    out = write_camera_track(tmp_path / "cameras.npz", {"sideline": tr}, fps=59.94)
    assert out == tmp_path / "cameras.npz"
    assert load_camera_track(out)["sideline"].num_frames == T
    # no suffix: np.savez appended .npz before, and callers rely on the returned path
    assert write_camera_track(tmp_path / "cams", {"sideline": tr}, fps=59.94) == tmp_path / "cams.npz"
    before = out.read_bytes()

    def boom(*_a, **_k):
        raise Boom("disk full")
    monkeypatch.setattr(np, "savez", boom)
    with pytest.raises(Boom):
        write_camera_track(out, {"sideline": tr}, fps=29.97)
    assert out.read_bytes() == before
    assert _no_temp_files(tmp_path)
