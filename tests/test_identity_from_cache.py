"""08c --from-cache after 08s: identities are keyed by the CURRENT global ids, not the cached tracker ids.

08s relabels ``global_player_id`` (never ``track_id``) in tracks.parquet: sideline 7 <- endzone track 12,
the endzone incumbent of 7 to a fresh id. 08c --from-cache must name the ids tracks.parquet now holds, with
the OCR votes carried over from tracks_identity.parquet row by row on (cam, frame, track_id).
"""
import importlib.util
import pickle
import sys
from pathlib import Path

import pandas as pd
import pytest

from nfl_gsplat.errors import SetupError

_spec = importlib.util.spec_from_file_location(
    "identity_all22", Path(__file__).resolve().parents[1] / "scripts" / "08c_identity_all22.py")
ident = importlib.util.module_from_spec(_spec)
sys.modules["identity_all22"] = ident
_spec.loader.exec_module(ident)

FRESH = 13


def _rows(cam, track_id, frames, jersey, margin):
    return [dict(frame=f, cam=cam, track_id=track_id, global_player_id=track_id, conf=0.9,
                 bbox_x1=0.0, bbox_y1=0.0, bbox_x2=10.0, bbox_y2=30.0, kit_margin=margin,
                 jersey_number_ocr=jersey, jersey_votes_win=5, jersey_votes_total=6, team=None)
            for f in frames]


def _play(tmp_path, *, ocr_in_tracks=True):
    """The cache as the twins stage left it (track_id == global_player_id), and tracks.parquet after 08s."""
    frames = range(10)
    cache = pd.DataFrame(
        _rows("sideline", 7, frames, 15, +1.0)        # KC #15 on the sideline, id 7
        + _rows("endzone", 12, frames, 15, +1.0)      # the same man in the endzone, still id 12
        + _rows("endzone", 7, frames, 87, -1.0))      # the endzone incumbent of 7: BAL #87
    cache.to_parquet(tmp_path / "tracks_identity.parquet", index=False)
    tracks = cache.copy()
    ez = tracks["cam"] == "endzone"
    tracks.loc[ez & (tracks["track_id"] == 7), "global_player_id"] = FRESH   # 08s: incumbent to a fresh id
    tracks.loc[ez & (tracks["track_id"] == 12), "global_player_id"] = 7      # 08s: sideline 7 <- endzone 12
    if not ocr_in_tracks:
        tracks = tracks.drop(columns=["jersey_number_ocr", "jersey_votes_win", "jersey_votes_total", "team"])
    tracks.to_parquet(tmp_path / "tracks.parquet", index=False)
    rosters = tmp_path / "rosters" / "2024"
    rosters.mkdir(parents=True)
    # the game's week, so the test runs with and without 08c's roster fallback (#39 removes it)
    pd.DataFrame([dict(team="KC", jersey_number=15.0, full_name="KC Fifteen", position="QB", week=1),
                  dict(team="BAL", jersey_number=87.0, full_name="BAL EightySeven", position="TE", week=1)]
                 ).to_parquet(rosters / "roster_weekly.parquet", index=False)
    return tmp_path


def _run(play, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["08c", "--play-dir", str(play), "--rosters", str(play / "rosters"),
                                      "--season", "2024", "--week", "1", "--teams", "KC,BAL",
                                      "--saturated", "KC", "--from-cache"])
    ident.main()
    return pickle.load(open(play / "identity_resolved.pkl", "rb"))["merged"]


@pytest.mark.parametrize("ocr_in_tracks", [True, False])
def test_from_cache_names_the_ids_08s_left(tmp_path, monkeypatch, ocr_in_tracks):
    merged = _run(_play(tmp_path, ocr_in_tracks=ocr_in_tracks), monkeypatch)
    # id 7 = sideline 7 and the endzone track moved onto it: both cameras vote #15 in the coloured kit
    assert (merged[7].team, merged[7].jersey, merged[7].player) == ("KC", 15, "KC Fifteen")
    # the incumbent's fresh id gets its own identity from its own votes
    assert (merged[FRESH].team, merged[FRESH].jersey, merged[FRESH].player) == ("BAL", 87, "BAL EightySeven")
    # id 12 holds no rows any more, so it holds no identity
    assert 12 not in merged
    out = pd.read_parquet(tmp_path / "tracks_identity.parquet")
    assert set(out["global_player_id"]) == {7, FRESH}
    assert len(out) == 30


def test_from_cache_refuses_a_row_the_cache_never_read(tmp_path, monkeypatch):
    play = _play(tmp_path)
    t = pd.read_parquet(play / "tracks.parquet")
    extra = t.iloc[[0]].assign(frame=99)
    pd.concat([t, extra]).to_parquet(play / "tracks.parquet", index=False)
    with pytest.raises(SetupError, match="without --from-cache"):
        _run(play, monkeypatch)


def test_jersey_votes_json_evidence_follows_the_rows_to_their_global_id(tmp_path, monkeypatch):
    # No vote counts in the cache: exclusivity reads 08j's per-camera-track counts. Sideline 20 also reads
    # KC #15 over the same frames; id 7 holds sideline 7 (4 crops) and endzone track 12 (4), so 8 against 5
    # keeps the name on 7. Keyed by track_id instead, 7 would count its old endzone incumbent (1) and tie.
    import json

    play = _play(tmp_path)
    for name in ("tracks.parquet", "tracks_identity.parquet"):
        t = pd.read_parquet(play / name)
        t = pd.concat([t, pd.DataFrame(_rows("sideline", 20, range(10), 15, +1.0))], ignore_index=True)
        t.drop(columns=["jersey_votes_win", "jersey_votes_total"]).to_parquet(play / name, index=False)
    (play / "jersey_votes.json").write_text(json.dumps(
        {"sideline,7": {"15": 4}, "endzone,12": {"15": 4}, "endzone,7": {"87": 1}, "sideline,20": {"15": 5}}))
    merged = _run(play, monkeypatch)
    assert merged[7].player == "KC Fifteen"
    assert merged[20].player == "P20"


def test_from_cache_keeps_both_boxes_of_an_overlapping_continuation(tmp_path, monkeypatch):
    # 08i gives one id to two tracks of a camera that overlap (a tracker re-acquiring a body while the
    # old track's tail still runs), so (cam, frame, track_id) repeats; only the box tells the rows apart
    play = _play(tmp_path)
    for name in ("tracks.parquet", "tracks_identity.parquet"):
        t = pd.read_parquet(play / name)
        tail = t[(t["cam"] == "sideline") & (t["frame"] >= 5)].assign(bbox_x1=100.0, bbox_x2=110.0)
        pd.concat([t, tail], ignore_index=True).to_parquet(play / name, index=False)
    merged = _run(play, monkeypatch)
    assert merged[7].player == "KC Fifteen"
    assert len(pd.read_parquet(play / "tracks_identity.parquet")) == 35
