"""08m, 08o, 08s, 08t and 08u relabel EVERY keypoint table present, not only keypoints_2d.parquet.

pipeline_play.sh feeds the triangulation and the fits keypoints_2d_ft2.parquet whenever it exists (play 1
from v106). Until 2026-12-16 these five stages rewrote keypoints_2d.parquet alone, so after any of them the
fine-tuned table still carried the old ids and the triangulation joined its joints to the wrong men. Each
test runs the script's main() on a tmp play dir holding both tables and checks that they agree afterwards,
and that the ft2 table got the same kind of backup the script makes for keypoints_2d."""
import importlib.util
import json
import pickle
import sys
from pathlib import Path

import pandas as pd
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
BOX = [100.0, 100.0, 160.0, 280.0]


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _tracks(rows):
    """rows: (cam, frame, id); track_id = global_player_id, one distinct box per row."""
    out = []
    for cam, f, pid in rows:
        x = BOX[0] + 200 * (pid % 7)
        out.append((cam, f, pid, pid, x, BOX[1], x + 60, BOX[3], 0.9, 1.0 if pid != 3 else -1.0))
    return pd.DataFrame(out, columns=["cam", "frame", "track_id", "global_player_id", "bbox_x1", "bbox_y1",
                                      "bbox_x2", "bbox_y2", "conf", "kit_margin"])


def _keypoints(rows, x0):
    out = []
    for cam, f, pid in rows:
        for j in range(2):
            out.append((cam, f, pid, j, x0 + f + j, float(pid), 0.9))     # y: the row's original id
    return pd.DataFrame(out, columns=["cam", "frame", "global_player_id", "joint", "x", "y", "conf"])


def _play(tmp_path, rows):
    _tracks(rows).to_parquet(tmp_path / "tracks.parquet", index=False)
    _keypoints(rows, 0.0).to_parquet(tmp_path / "keypoints_2d.parquet", index=False)
    _keypoints(rows, 1000.0).to_parquet(tmp_path / "keypoints_2d_ft2.parquet", index=False)


def _ids(path):
    k = pd.read_parquet(path)
    return {(str(r.cam), int(r.frame), int(r.joint), int(r.y)): int(r.global_player_id) for r in k.itertuples()}


def _agree(tmp_path):
    a, b = _ids(tmp_path / "keypoints_2d.parquet"), _ids(tmp_path / "keypoints_2d_ft2.parquet")
    assert a == b, "keypoints_2d_ft2.parquet does not carry the same ids as keypoints_2d.parquet"
    return a


def _run(monkeypatch, mod, *argv):
    monkeypatch.setattr(sys, "argv", [mod.__name__, *argv])
    mod.main()


def test_keypoint_tables_lists_the_ones_present_pretrained_first(tmp_path):
    from nfl_gsplat.tracking.relabel import keypoint_tables

    assert keypoint_tables(tmp_path) == []
    (tmp_path / "keypoints_2d_ft2.parquet").write_bytes(b"")
    assert keypoint_tables(tmp_path) == [tmp_path / "keypoints_2d_ft2.parquet"]
    (tmp_path / "keypoints_2d.parquet").write_bytes(b"")
    assert keypoint_tables(tmp_path) == [tmp_path / "keypoints_2d.parquet", tmp_path / "keypoints_2d_ft2.parquet"]


def test_08m_relabels_the_ft2_table_by_its_boxes(tmp_path, monkeypatch):
    mod = _load("relabel_caches_08m", "08m_relabel_caches.py")
    monkeypatch.setattr(mod, "assert_numpy1_for_pickles", lambda: None)
    rows = [("sideline", f, 7) for f in range(5)] + [("sideline", f, 2) for f in range(5)]
    _play(tmp_path, rows)
    new = _tracks(rows)
    new.loc[new["track_id"] == 7, "track_id"] = 99          # same boxes, id 7 renumbered 99
    new.to_parquet(tmp_path / "tracks_identity.parquet", index=False)
    _run(monkeypatch, mod, "--play-dir", str(tmp_path))
    ids = _agree(tmp_path)
    assert sorted(set(ids.values())) == [2, 99]
    assert (tmp_path / "keypoints_2d_ft2_oldids.parquet").exists()
    assert set(pd.read_parquet(tmp_path / "keypoints_2d_ft2_oldids.parquet").global_player_id) == {2, 7}


def test_08o_folds_the_twin_in_the_ft2_table_too(tmp_path, monkeypatch):
    mod = _load("merge_twins_08o", "08o_merge_twins.py")
    monkeypatch.setattr(mod, "assert_numpy1_for_pickles", lambda: None)
    monkeypatch.setattr(mod, "load_camera_track", lambda p: None)
    monkeypatch.setattr(mod, "ankle_ground", lambda kdf, tracks: {})
    # 99 has more boxes, so it survives and 7 folds into it
    monkeypatch.setattr(mod, "twin_pairs", lambda df, ank, teams, cam, **kw: [(99, 7, 0.05, 0.5, 20)]
                        if cam == "sideline" else [])
    rows = [("sideline", f, 99) for f in range(8)] + [("sideline", f, 7) for f in range(8, 12)]
    _play(tmp_path, rows)
    pickle.dump({"merged": {}}, open(tmp_path / "identity_resolved.pkl", "wb"))
    _run(monkeypatch, mod, "--play-dir", str(tmp_path))
    ids = _agree(tmp_path)
    assert set(ids.values()) == {99}
    assert set(pd.read_parquet(tmp_path / "keypoints_2d_ft2_pretwin.parquet").global_player_id) == {7, 99}


def test_08s_moves_the_endzone_track_in_the_ft2_table_too(tmp_path, monkeypatch):
    mod = _load("apply_pairs_08s", "08s_apply_pairs.py")
    rows = ([("sideline", f, 99) for f in range(10)] + [("endzone", f, 7) for f in range(10)]
            + [("sideline", f, 7) for f in range(10)])
    _play(tmp_path, rows)
    (tmp_path / "pair_proposal.json").write_text(json.dumps({
        "cam": "sideline", "other": "endzone", "offset": 0,
        "proposals": [{"own_id": 99, "other_id": 7, "frame_from": 0, "frame_to": 9, "ray_miss_m": 0.1,
                       "ground_gap_m": 0.2, "frames": 10, "kind": "test"}]}))
    _run(monkeypatch, mod, "--play-dir", str(tmp_path))
    ids = _agree(tmp_path)
    assert {v for (cam, _f, _j, _o), v in ids.items() if cam == "endzone"} == {99}
    assert {v for (cam, _f, _j, _o), v in ids.items() if cam == "sideline"} == {7, 99}
    assert set(pd.read_parquet(tmp_path / "keypoints_2d_ft2_prepair.parquet").global_player_id) == {7, 99}


@pytest.fixture
def geometry_stubbed():
    def stub(mod, monkeypatch):
        monkeypatch.setattr(mod, "load_camera_track", lambda p: None)
        monkeypatch.setattr(mod, "ankle_ground", lambda *a, **k: {})
        monkeypatch.setattr(mod, "ground_positions", lambda *a, **k: {})
        monkeypatch.setattr(mod, "clip_offset", lambda p: 0)
    return stub


def test_08t_cuts_the_ft2_table_at_the_same_frame(tmp_path, monkeypatch, geometry_stubbed):
    mod = _load("cut_switches_08t", "08t_cut_track_switches.py")
    geometry_stubbed(mod, monkeypatch)
    monkeypatch.setattr(mod, "plan_cuts", lambda S, E: [(7, 4, "switch", "test")])
    rows = [("sideline", f, 7) for f in range(10)] + [("endzone", f, 98) for f in range(10)]
    _play(tmp_path, rows)
    (tmp_path / "cameras.npz").write_bytes(b"")
    _run(monkeypatch, mod, "--play-dir", str(tmp_path), "--apply", "--max-frame", "470", "--teams", "KC,BAL", "--saturated", "KC")
    ids = _agree(tmp_path)
    assert {v for (cam, f, _j, _o), v in ids.items() if cam == "sideline" and f > 4} == {99}
    assert {v for (cam, f, _j, _o), v in ids.items() if cam == "sideline" and f <= 4} == {7}
    assert set(pd.read_parquet(tmp_path / "keypoints_2d_ft2.parquet.pre08t").global_player_id) == {7, 98}


def test_08u_unpairs_the_interval_in_the_ft2_table_too(tmp_path, monkeypatch, geometry_stubbed):
    mod = _load("unpair_08u", "08u_unpair_bad_runs.py")
    geometry_stubbed(mod, monkeypatch)
    monkeypatch.setattr(mod, "plan_unpairings", lambda S, E: [(7, "sideline", 3, 6, "test")])
    rows = [("sideline", f, 7) for f in range(10)] + [("endzone", f, 98) for f in range(10)]
    _play(tmp_path, rows)
    (tmp_path / "cameras.npz").write_bytes(b"")
    _run(monkeypatch, mod, "--play-dir", str(tmp_path), "--apply", "--teams", "KC,BAL", "--saturated", "KC")
    ids = _agree(tmp_path)
    assert {v for (cam, f, _j, _o), v in ids.items() if cam == "sideline" and 3 <= f <= 6} == {99}
    assert {v for (cam, f, _j, _o), v in ids.items() if cam == "sideline" and not 3 <= f <= 6} == {7}
    assert set(pd.read_parquet(tmp_path / "keypoints_2d_ft2.parquet.pre08u").global_player_id) == {7, 98}
