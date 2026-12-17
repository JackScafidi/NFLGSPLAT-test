"""A minted id (08s's spare, 08t's tail, 08u's intruder) must be new to every table and cache keyed by id.

The trap: 08s moves an endzone-only track's rows from id e to a sideline id, so e vanishes from
global_player_id while its rows still carry track_id e and identity_resolved.pkl, pair_proposal.json and
the pose caches still hold entries under e. ``max(global_player_id) + 1`` then hands e to a new fragment,
which inherits a stranger's name, team and pose.
"""
import dataclasses
import importlib.util
import json
import pickle
import sys
from pathlib import Path

import pandas as pd
import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.tracking.relabel import cached_ids, fresh_id

ROOT = Path(__file__).resolve().parents[1]


def _script(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@dataclasses.dataclass(frozen=True)
class Ident:
    player: str
    team: str = ""



def _rows(cam, track_id, gid, frames):
    return [{"cam": cam, "frame": f, "track_id": track_id, "global_player_id": gid,
             "bbox_x1": 0.0, "bbox_y1": 0.0, "bbox_x2": 1.0, "bbox_y2": 2.0} for f in frames]


def _after_08s():
    """Endzone track 9 (endzone-only, the top id) already moved onto sideline id 5: no row carries
    global id 9 any more, but its rows still carry track_id 9."""
    return pd.DataFrame(_rows("sideline", 5, 5, range(0, 50)) + _rows("sideline", 8, 8, range(0, 50))
                        + _rows("endzone", 9, 5, range(0, 50)))


# ---- the helper ------------------------------------------------------------------------------------------

def test_fresh_id_counts_both_id_columns():
    df = _after_08s()
    assert int(df["global_player_id"].max()) + 1 == 9          # the old mint: reuses the vacated 9
    assert fresh_id([df]) == 10


def test_fresh_id_counts_every_table_and_the_cache_keys():
    df = _after_08s()
    kp = pd.DataFrame({"cam": ["endzone"], "frame": [0], "global_player_id": [12]})
    assert fresh_id([df, kp]) == 13
    assert fresh_id([df, kp], ids={40, 3}) == 41
    assert fresh_id([df], ids=[]) == 10


def test_fresh_id_refuses_a_table_without_an_id_column():
    with pytest.raises(SetupError, match="no track_id or global_player_id"):
        fresh_id([pd.DataFrame({"frame": [1]})])
    with pytest.raises(SetupError, match="nothing to mint"):
        fresh_id([])


def test_cached_ids_reads_identity_and_proposal_keys(tmp_path):
    ident = {"merged": {9: Ident("stranger"), 5: Ident("five")}, "roles": {11: "QB"},
             "stitch": {"sideline": {21: 5}}}
    pickle.dump(ident, open(tmp_path / "identity_resolved.pkl", "wb"))
    (tmp_path / "pair_proposal.json").write_text(json.dumps(
        {"cam": "sideline", "other": "endzone", "proposals": [{"own_id": 5, "other_id": 30}]}))
    assert cached_ids(tmp_path) == {5, 9, 11, 21, 30}
    # an already-loaded blob is used instead of the file
    assert cached_ids(tmp_path, identity={"merged": {2: None}}, proposal={"proposals": []}) == {2}
    assert cached_ids(tmp_path / "nowhere") == set()


# ---- the three scripts, on the reviewer's scenario --------------------------------------------------------

def _play(tmp_path, tracks):
    P = tmp_path / "play"
    P.mkdir()
    tracks.to_parquet(P / "tracks.parquet", index=False)
    tracks[["cam", "frame", "global_player_id"]].to_parquet(P / "keypoints_2d.parquet", index=False)
    (P / "cameras.npz").write_bytes(b"")
    pickle.dump({"merged": {9: Ident("stranger", "KC"), 5: Ident("five", "KC"), 8: Ident("eight", "BAL")}},
                open(P / "identity_resolved.pkl", "wb"))
    return P


def test_08s_spare_id_skips_the_id_its_own_first_move_vacated(tmp_path, monkeypatch):
    """Proposal 1 moves endzone 9 (the top id) onto sideline 5; proposal 2 must evict endzone incumbent 3
    to a spare. The old mint gave it 9 -- the vacated endzone track's number."""
    t = pd.DataFrame(_rows("sideline", 3, 3, range(0, 50)) + _rows("sideline", 5, 5, range(0, 50))
                     + _rows("sideline", 8, 8, range(0, 50)) + _rows("endzone", 3, 3, range(0, 50))
                     + _rows("endzone", 4, 4, range(0, 50)) + _rows("endzone", 9, 9, range(0, 50)))
    P = _play(tmp_path, t)
    row = {"ray_miss_m": 0.1, "ground_gap_m": 0.1, "frames": 50, "kind": "x", "rejected": None,
           "frame_from": 0, "frame_to": 49}
    (P / "pair_proposal.json").write_text(json.dumps({"cam": "sideline", "other": "endzone", "offset": 0,
                                                     "proposals": [{**row, "own_id": 5, "other_id": 9},
                                                                   {**row, "own_id": 3, "other_id": 4}]}))
    mod = _script("apply_pairs_fresh", "08s_apply_pairs.py")
    monkeypatch.setattr(sys, "argv", ["08s", "--play-dir", str(P), "--give-up-incumbent"])
    mod.main()
    out = pd.read_parquet(P / "tracks.parquet")
    spare = set(out.loc[(out["cam"] == "endzone") & (out["track_id"] == 3), "global_player_id"])
    assert spare == {10}
    assert 9 not in set(out["global_player_id"])


def _stub_geometry(mod, monkeypatch):
    monkeypatch.setattr(mod, "load_camera_track", lambda p: None)
    monkeypatch.setattr(mod, "clip_offset", lambda P: 0)
    monkeypatch.setattr(mod, "ankle_ground", lambda *a, **k: None)
    monkeypatch.setattr(mod, "ground_positions", lambda *a, **k: {})


def test_08t_tail_id_skips_a_vacated_endzone_id(tmp_path, monkeypatch):
    P = _play(tmp_path, _after_08s())
    mod = _script("cuts_fresh", "08t_cut_track_switches.py")
    _stub_geometry(mod, monkeypatch)
    monkeypatch.setattr(mod, "plan_cuts", lambda S, E: [(8, 24, "switch", "stub")])
    monkeypatch.setattr(sys, "argv", ["08t", "--play-dir", str(P), "--apply", "--max-frame", "1000", "--teams", "KC,BAL", "--saturated", "KC"])
    mod.main()
    out = pd.read_parquet(P / "tracks.parquet")
    assert set(out.loc[(out["track_id"] == 8) & (out["frame"] > 24), "global_player_id"]) == {10}
    assert pickle.load(open(P / "identity_resolved.pkl", "rb"))["merged"][9].player == "stranger"


def test_08u_intruder_id_skips_a_vacated_endzone_id(tmp_path, monkeypatch):
    P = _play(tmp_path, _after_08s())
    mod = _script("unpair_fresh", "08u_unpair_bad_runs.py")
    _stub_geometry(mod, monkeypatch)
    monkeypatch.setattr(mod, "plan_unpairings", lambda S, E: [(8, "sideline", 10, 20, "stub")])
    monkeypatch.setattr(sys, "argv", ["08u", "--play-dir", str(P), "--apply", "--teams", "KC,BAL", "--saturated", "KC"])
    mod.main()
    out = pd.read_parquet(P / "tracks.parquet")
    moved = out[(out["track_id"] == 8) & out["frame"].between(10, 20)]
    assert set(moved["global_player_id"]) == {10}
