"""05c's checkpoint: an interruption costs one batch, and a cache never outlives its tracks.

The module is tested directly, then 05c's main() is run end to end with the
network and the video stubbed, so the resume and staleness rules are checked
where they are used.
"""
from __future__ import annotations

import importlib.util
import pickle
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.pose.pose_checkpoint import PoseCheckpoint, crop_boxes_of, frame_key, frame_keys_of

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "05c_pose_play.py"


def _tracks(rows):
    return pd.DataFrame(rows, columns=["cam", "frame", "track_id",
                                       "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"])


def _boxes(df, w=300, h=200):
    return crop_boxes_of(df, w, h, 16, 32)


def test_frame_key_ignores_row_order_and_subpixel_noise():
    a = [(1, 10.2, 20.0, 50.9, 120.0), (2, 0.0, 0.0, 40.0, 90.0)]
    b = [(2, 0.4, 0.0, 40.0, 90.0), (1, 10.0, 20.7, 50.1, 120.3)]
    assert frame_key(a) == frame_key(b)
    assert frame_key(a) != frame_key([(3, 10, 20, 50, 120), (2, 0, 0, 40, 90)])


def test_batches_survive_a_kill_and_the_final_file_keeps_its_format(tmp_path):
    out = tmp_path / "poses.json"
    ck = PoseCheckpoint(out, "sideline", 6)
    ck.add_batch({0: {1: {"b": 0}}}, {0: "k0"})
    ck.add_batch({6: {1: {"b": 6}}}, {6: "k6"})
    # killed here: no final file, two shards
    assert not out.exists()
    again = PoseCheckpoint(out, "sideline", 6).load()
    assert again.done({0, 6, 12}) == {0, 6}
    again.add_batch({12: {1: {"b": 12}}}, {12: "k12"})
    assert sorted(p.name for p in again.shard_dir.iterdir()) == ["00001.pkl", "00002.pkl",
                                                                 "00003.pkl"]
    again.finish()
    blob = pickle.load(open(out, "rb"))
    assert blob["cam"] == "sideline" and blob["stride"] == 6
    assert sorted(blob["frames"]) == [0, 6, 12]
    assert blob["frame_keys"] == {0: "k0", 6: "k6", 12: "k12"}
    assert not again.shard_dir.exists()


def test_each_shard_holds_only_its_batch(tmp_path):
    """The old checkpoint rewrote the whole cache per batch: bytes grew with the
    square of the play's length."""
    ck = PoseCheckpoint(tmp_path / "p.json", "sideline", 1)
    for k in range(5):
        ck.add_batch({k: {1: {"x": np.zeros(100)}}}, {k: str(k)})
    sizes = [p.stat().st_size for p in sorted(ck.shard_dir.iterdir())]
    assert max(sizes) - min(sizes) < 16


def test_a_damaged_shard_costs_its_batch_only(tmp_path):
    ck = PoseCheckpoint(tmp_path / "p.json", "sideline", 1)
    ck.add_batch({0: {1: {}}}, {0: "a"})
    ck.add_batch({1: {1: {}}}, {1: "b"})
    (ck.shard_dir / "00001.pkl").write_bytes(b"\x80\x04\x95truncated")
    again = PoseCheckpoint(tmp_path / "p.json", "sideline", 1).load()
    assert again.done({0, 1}) == {1}
    # the next shard does not overwrite an existing one
    assert again.add_batch({2: {}}, {2: "c"}).name == "00003.pkl"


def test_an_unreadable_final_file_keeps_the_shards(tmp_path):
    out = tmp_path / "p.json"
    ck = PoseCheckpoint(out, "sideline", 1)
    ck.add_batch({4: {1: {}}}, {4: "a"})
    out.write_bytes(b"\x80\x04\x95truncated")
    assert PoseCheckpoint(out, "sideline", 1).load().done({4}) == {4}


def test_another_cameras_cache_is_refused(tmp_path):
    out = tmp_path / "p.json"
    PoseCheckpoint(out, "endzone", 1).finish()
    with pytest.raises(SetupError, match="Refusing to mix two cameras"):
        PoseCheckpoint(out, "sideline", 1).load()


def test_frames_whose_boxes_changed_are_posed_again(tmp_path):
    before = _tracks([("sideline", 0, 1, 0, 0, 40, 90), ("sideline", 0, 2, 50, 0, 90, 90),
                      ("sideline", 6, 1, 0, 0, 40, 90), ("sideline", 12, 7, 0, 0, 40, 90)])
    keys = frame_keys_of(before)
    ck = PoseCheckpoint(tmp_path / "p.json", "sideline", 6)
    ck.add_batch({0: {1: {}, 2: {}}, 6: {1: {}}, 12: {7: {}}}, keys)
    # link swapped ids 1 and 2 on frame 0, and track 7 no longer exists
    after = _tracks([("sideline", 0, 2, 0, 0, 40, 90), ("sideline", 0, 1, 50, 0, 90, 90),
                     ("sideline", 6, 1, 0, 0, 40, 90)])
    again = PoseCheckpoint(tmp_path / "p.json", "sideline", 6).load()
    counts = again.reconcile(frame_keys_of(after), _boxes(after))
    assert counts == {"kept": 1, "stale": 1, "legacy_kept": 0, "legacy_dropped": 0, "gone": 1}
    assert again.done({0, 6, 12}) == {6}


def _legacy(out, frames):
    with open(out, "wb") as fh:
        pickle.dump({"cam": "sideline", "stride": 6, "frames": frames}, fh)


def test_a_cache_written_before_keys_resumes_when_its_boxes_are_todays(tmp_path):
    out = tmp_path / "p.json"
    _legacy(out, {0: {1: {"bbox": np.float32([0, 0, 40, 90])}},
                  6: {1: {"bbox": np.float32([0, 0, 40, 90])}}})
    today = _tracks([("sideline", 0, 1, 0, 0, 40.7, 90), ("sideline", 6, 1, 0, 0, 40, 90)])
    ck = PoseCheckpoint(out, "sideline", 6).load()
    counts = ck.reconcile(frame_keys_of(today), _boxes(today))
    assert counts["legacy_kept"] == 2 and counts["legacy_dropped"] == 0
    assert ck.done({0, 6, 12}) == {0, 6}
    assert ck.keys[0] == frame_keys_of(today)[0]          # checked once, keyed from now on


def test_a_cache_written_before_keys_is_not_trusted_after_a_relabel(tmp_path):
    """Play 1's caches have no keys. After link re-ran and swapped two ids, keeping
    them would pose each man as the other: the case the keys exist for."""
    out = tmp_path / "p.json"
    _legacy(out, {0: {1: {"bbox": np.float32([10, 10, 60, 110])}, 2: {"bbox": np.float32([100, 10, 150, 110])}},
                  6: {1: {"bbox": np.float32([10, 10, 60, 110])}, 2: {"bbox": np.float32([100, 10, 150, 110])}},
                  12: {1: {}}})
    today = _tracks([("sideline", 0, 1, 10, 10, 60, 110), ("sideline", 0, 2, 100, 10, 150, 110),
                     ("sideline", 6, 2, 10, 10, 60, 110), ("sideline", 6, 1, 100, 10, 150, 110),
                     ("sideline", 12, 1, 10, 10, 60, 110)])
    ck = PoseCheckpoint(out, "sideline", 6).load()
    counts = ck.reconcile(frame_keys_of(today), _boxes(today))
    assert counts["legacy_kept"] == 1 and counts["legacy_dropped"] == 2
    assert ck.done({0, 6, 12}) == {0}       # 12's record has no box, so it can't be checked


def test_legacy_frames_are_compared_as_05c_crops_them(tmp_path):
    """A box too small to pose is not expected in the cache, and a box over the frame's
    edge is compared clamped, as 05c crops it."""
    out = tmp_path / "p.json"
    _legacy(out, {0: {1: {"bbox": np.float32([0, 0, 40, 90])}, 6: {"bbox": np.float32([260, 0, 300, 90])}}})
    today = _tracks([("sideline", 0, 1, 0, 0, 40, 90), ("sideline", 0, 5, 200, 0, 205, 10),
                     ("sideline", 0, 6, 260, 0, 330, 90)])
    assert _boxes(today)[0] == {1: (0, 0, 40, 90), 6: (260, 0, 300, 90)}
    ck = PoseCheckpoint(out, "sideline", 6).load()
    assert ck.reconcile(frame_keys_of(today), _boxes(today))["legacy_kept"] == 1


# -- 05c end to end, network and video stubbed --------------------------------------

def _load_script(monkeypatch, n_frames, calls, die_after=None):
    fake = types.ModuleType("nfl_gsplat.pose.smplestx_infer")

    class Cfg:
        pass

    def infer_crops(crops, bboxes, cfg):
        calls.append(len(crops))
        if die_after is not None and len(calls) > die_after:
            raise KeyboardInterrupt
        n = len(crops)
        z = np.zeros((n, 3), np.float32)
        return {"betas": np.zeros((n, 10)), "body_pose": np.zeros((n, 63)),
                "global_orient": z, "transl": bboxes[:, :3].astype(np.float32),
                "joints2d": np.zeros((n, 22, 2)), "joints3d_cam": np.zeros((n, 22, 3))}

    fake.SMPLestXConfig, fake.infer_crops = Cfg, infer_crops
    monkeypatch.setitem(sys.modules, "nfl_gsplat.pose.smplestx_infer", fake)
    import nfl_gsplat.utils.video as video

    def frames(path, stride=1):
        for i in range(n_frames):
            yield i, np.zeros((200, 300, 3), np.uint8)

    monkeypatch.setattr(video, "iter_frames", frames)
    spec = importlib.util.spec_from_file_location("pose_play_05c", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    track = types.SimpleNamespace(conf=np.ones(n_frames))
    monkeypatch.setattr(mod, "load_camera_track", lambda p: {"sideline": track})
    return mod


def _run(mod, monkeypatch, play, out, *extra):
    monkeypatch.setattr(sys, "argv", ["05c", "--play-dir", str(play), "--cam", "sideline",
                                      "--stride", "1", "--out", str(out), *extra])
    mod.main()


def _write_tracks(play, n_frames, swap_from=None):
    rows = []
    for f in range(n_frames):
        a, b = (2, 1) if swap_from is not None and f >= swap_from else (1, 2)
        rows += [("sideline", f, a, 10, 10, 60, 110), ("sideline", f, b, 100, 10, 150, 110)]
    _tracks(rows).to_parquet(play / "tracks.parquet")


def test_05c_resumes_a_killed_run_without_reposing_finished_batches(tmp_path, monkeypatch):
    play, out = tmp_path, tmp_path / "poses_sideline.json"
    _write_tracks(play, 32)
    calls: list[int] = []
    mod = _load_script(monkeypatch, 32, calls, die_after=2)
    with pytest.raises(KeyboardInterrupt):
        _run(mod, monkeypatch, play, out)
    assert len(list((tmp_path / "poses_sideline.json.shards").iterdir())) == 2
    calls.clear()
    mod = _load_script(monkeypatch, 32, calls)
    _run(mod, monkeypatch, play, out)
    assert len(calls) == 2              # 16 of 32 frames left = two batches of 8
    blob = pickle.load(open(out, "rb"))
    assert sorted(blob["frames"]) == list(range(32))
    assert set(blob["frames"][0]) == {1, 2}


def test_05c_reposes_frames_whose_tracks_were_relabelled(tmp_path, monkeypatch):
    play, out = tmp_path, tmp_path / "poses_sideline.json"
    _write_tracks(play, 16)
    calls: list[int] = []
    _run(_load_script(monkeypatch, 16, calls), monkeypatch, play, out)
    _write_tracks(play, 16, swap_from=8)  # link re-ran and swapped two ids from frame 8
    calls.clear()
    _run(_load_script(monkeypatch, 16, calls), monkeypatch, play, out)
    assert sum(calls) == 16               # frames 8..15, two crops each
    blob = pickle.load(open(out, "rb"))
    # id 1's box on frame 8 is the right-hand one now, and so is its pose
    assert float(blob["frames"][8][1]["bbox"][0]) == 100.0
    assert float(blob["frames"][0][1]["bbox"][0]) == 10.0


def test_05c_with_nothing_left_writes_no_new_poses(tmp_path, monkeypatch):
    play, out = tmp_path, tmp_path / "poses_sideline.json"
    _write_tracks(play, 8)
    calls: list[int] = []
    _run(_load_script(monkeypatch, 8, calls), monkeypatch, play, out)
    calls.clear()
    _run(_load_script(monkeypatch, 8, calls), monkeypatch, play, out)
    assert calls == []


def test_05c_no_resume_drops_old_shards(tmp_path, monkeypatch):
    play, out = tmp_path, tmp_path / "poses_sideline.json"
    _write_tracks(play, 16)
    stale = PoseCheckpoint(out, "sideline", 1)
    stale.add_batch({0: {9: {"bbox": np.zeros(4)}}}, {0: "old"})
    calls: list[int] = []
    _run(_load_script(monkeypatch, 16, calls), monkeypatch, play, out, "--no-resume")
    blob = pickle.load(open(out, "rb"))
    assert 9 not in blob["frames"][0]


def test_05c_reposes_a_legacy_cache_after_a_relabel(tmp_path, monkeypatch):
    play, out = tmp_path, tmp_path / "poses_sideline.json"
    _write_tracks(play, 16)
    calls: list[int] = []
    _run(_load_script(monkeypatch, 16, calls), monkeypatch, play, out)
    blob = pickle.load(open(out, "rb"))
    blob.pop("frame_keys")                  # as play 1's caches are: written before keys
    with open(out, "wb") as fh:
        pickle.dump(blob, fh)
    _write_tracks(play, 16, swap_from=8)
    calls.clear()
    _run(_load_script(monkeypatch, 16, calls), monkeypatch, play, out)
    assert sum(calls) == 16                 # frames 8..15, two crops each; 0..7 verified and kept
    blob = pickle.load(open(out, "rb"))
    assert float(blob["frames"][8][1]["bbox"][0]) == 100.0
    assert float(blob["frames"][0][1]["bbox"][0]) == 10.0
    assert sorted(blob["frame_keys"]) == list(range(16))


def test_05c_ids_reposes_an_asked_id_that_moved(tmp_path, monkeypatch):
    play, out = tmp_path, tmp_path / "poses_sideline.json"
    _write_tracks(play, 8)
    calls: list[int] = []
    _run(_load_script(monkeypatch, 8, calls), monkeypatch, play, out)
    _write_tracks(play, 8, swap_from=4)
    calls.clear()
    _run(_load_script(monkeypatch, 8, calls), monkeypatch, play, out, "--ids", "1")
    assert sum(calls) == 4                  # id 1 on frames 4..7 only
    blob = pickle.load(open(out, "rb"))
    assert float(blob["frames"][5][1]["bbox"][0]) == 100.0
    assert float(blob["frames"][1][1]["bbox"][0]) == 10.0
