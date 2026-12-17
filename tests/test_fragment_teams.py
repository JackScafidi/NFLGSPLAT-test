"""08t and 08u name a fragment's team through the game's own kits, and the fragment starts unnamed.

Until 2026-12 both scripts mapped the kit vote to "KC" (coloured) or "BAL" (white) -- play 1's teams --
so on any other game 08t's tail test (tail team == head team) never held and every candidate tail was
cut and flagged CROSS-TEAM; and a fragment was a copy of the head's identity with the team swapped, so
the new id carried the head player's number, name and height (two ids, one name; no 08c runs after).

The scripts' main() runs on a tiny synthetic play-dir: the camera geometry (cameras.npz, ankles, ground
positions) is stubbed so each row's position is its own x/y columns.
"""
import importlib.util
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.identity.merge_cameras import PlayerIdentity


def _load(name, file):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parents[1] / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cuts = _load("cuts_teams", "08t_cut_track_switches.py")
unpair = _load("unpair_teams", "08u_unpair_bad_runs.py")


def _ground(df, tracks, **_kw):
    out: dict = {}
    for r in df.itertuples():
        out.setdefault(int(r.frame), {})[int(r.global_player_id)] = np.array([r.x, r.y], float)
    return out


def _stub_geometry(monkeypatch, mod):
    monkeypatch.setattr(mod, "load_camera_track", lambda p: None)
    monkeypatch.setattr(mod, "ankle_ground", lambda *a, **k: {})
    monkeypatch.setattr(mod, "ground_positions", _ground)
    monkeypatch.setattr(mod, "clip_offset", lambda p: 0)


def _rows(cam, frames, xy, margin, pid=19):
    return pd.DataFrame({"cam": cam, "frame": list(frames), "track_id": pid, "global_player_id": pid,
                         "x": xy[0], "y": xy[1], "kit_margin": margin})


HEAD = PlayerIdentity(jersey=12, player="Head Player", team="SEA", height_m=2.01, weight_lb=250.0,
                      tracks={"sideline": 19, "endzone": 19})


def _play(tmp_path, tracks):
    tracks.to_parquet(tmp_path / "tracks.parquet", index=False)
    tracks[["cam", "frame", "global_player_id"]].to_parquet(tmp_path / "keypoints_2d.parquet", index=False)
    (tmp_path / "cameras.npz").write_bytes(b"")
    pickle.dump({"merged": {19: HEAD}, "stitch": {}}, open(tmp_path / "identity_resolved.pkl", "wb"))
    return tmp_path


def _run(monkeypatch, mod, argv):
    _stub_geometry(monkeypatch, mod)
    monkeypatch.setattr(sys, "argv", ["script", *argv])
    mod.main()


def _welded(tail_margin):
    # play 1's id 19 shape: a sideline span, then after a gap an endzone span under the same id
    return pd.concat([_rows("sideline", range(0, 41), (0.0, 0.0), 0.8),
                      _rows("endzone", range(50, 91), (3.0, 0.0), tail_margin)], ignore_index=True)


SEA_ARI = ["--teams", "SEA,ARI", "--saturated", "SEA"]


def test_08t_keeps_a_same_team_tail_on_a_game_that_is_not_play_1(tmp_path, monkeypatch, capsys):
    P = _play(tmp_path, _welded(tail_margin=0.8))            # the tail is in the coloured kit: SEA, like the head
    _run(monkeypatch, cuts, ["--play-dir", str(P), "--max-frame", "999", "--apply", *SEA_ARI])
    assert "0 cuts" in capsys.readouterr().out
    assert set(pd.read_parquet(P / "tracks.parquet")["global_player_id"]) == {19}


def test_08t_cuts_an_other_team_tail_into_an_unnamed_fragment(tmp_path, monkeypatch, capsys):
    P = _play(tmp_path, _welded(tail_margin=-0.8))           # the tail is in the white kit: ARI
    _run(monkeypatch, cuts, ["--play-dir", str(P), "--max-frame", "999", "--apply", *SEA_ARI])
    out = capsys.readouterr().out
    assert "head SEA, tail ARI" in out and "CROSS-TEAM" in out
    merged = pickle.load(open(P / "identity_resolved.pkl", "rb"))["merged"]
    new = max(merged)
    assert new != 19 and merged[19] == HEAD
    frag = merged[new]
    assert (frag.jersey, frag.player, frag.team) == (0, f"P{new}", "ARI")
    assert frag.height_m != HEAD.height_m and frag.weight_lb != HEAD.weight_lb


def test_08u_fragment_is_unnamed_in_its_own_kits_team(tmp_path, monkeypatch):
    # a handover 5 m apart: the later (endzone) span is another man, in the white kit
    tracks = pd.concat([_rows("sideline", range(0, 41), (0.0, 0.0), 0.8),
                        _rows("endzone", range(45, 91), (5.0, 0.0), -0.8)], ignore_index=True)
    P = _play(tmp_path, tracks)
    _run(monkeypatch, unpair, ["--play-dir", str(P), "--apply", *SEA_ARI])
    merged = pickle.load(open(P / "identity_resolved.pkl", "rb"))["merged"]
    new = max(merged)
    assert new != 19 and merged[19] == HEAD
    frag = merged[new]
    assert (frag.jersey, frag.player, frag.team) == (0, f"P{new}", "ARI")
    assert frag.height_m != HEAD.height_m and frag.weight_lb != HEAD.weight_lb


@pytest.mark.parametrize("mod", [cuts, unpair], ids=["08t", "08u"])
@pytest.mark.parametrize("argv", [["--teams", "SEA,ARI"], ["--saturated", "SEA"]], ids=["no-saturated", "no-teams"])
def test_the_kits_teams_are_required(tmp_path, monkeypatch, mod, argv):
    P = _play(tmp_path, _welded(0.8))
    with pytest.raises(SystemExit):
        _run(monkeypatch, mod, ["--play-dir", str(P), "--max-frame", "999", *argv]
             if mod is cuts else ["--play-dir", str(P), *argv])


@pytest.mark.parametrize("mod", [cuts, unpair], ids=["08t", "08u"])
@pytest.mark.parametrize("teams,saturated", [("SEA,ARI", "KC"), ("SEA", "SEA"), ("SEA,SEA", "SEA"),
                                             ("SEA,ARI,KC", "SEA")])
def test_inconsistent_teams_fail_loudly(tmp_path, monkeypatch, mod, teams, saturated):
    P = _play(tmp_path, _welded(0.8))
    extra = ["--max-frame", "999"] if mod is cuts else []
    with pytest.raises(SetupError, match="--teams|--saturated"):
        _run(monkeypatch, mod, ["--play-dir", str(P), *extra, "--teams", teams, "--saturated", saturated])
