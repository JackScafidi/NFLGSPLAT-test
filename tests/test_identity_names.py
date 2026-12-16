"""identity.names: a real name starting with P is a name, and #0 is a number.

Every reader tested "unnamed" with ``str(player).startswith("P")``, which is
also true of Patrick Mahomes. These are the four places that cost.
"""
from __future__ import annotations

import pickle

from nfl_gsplat.identity.exclusive import exclusive_names
from nfl_gsplat.identity.merge_cameras import PlayerIdentity
from nfl_gsplat.identity.names import has_number, is_named, is_placeholder
from nfl_gsplat.identity.roles import POSITION_BUILDS, apply_role_builds, roles_from_roster


def _pi(jersey, player, team="KC", h=1.85, w=0.0):
    return PlayerIdentity(jersey=jersey, player=player, team=team, height_m=h, weight_lb=w,
                          tracks={"sideline": 0, "endzone": 0})


def test_placeholders_and_names():
    assert is_placeholder("P17") and is_placeholder("P0") and is_placeholder(None) and is_placeholder("")
    assert is_named(_pi(15, "Patrick Mahomes")) and not is_named(_pi(0, "P4"))
    for name in ("Patrick Mahomes", "Parker Washington", "P", "P17x", "Pacheco"):
        assert not is_placeholder(name), name


def test_numbers():
    assert has_number(_pi(15, "Patrick Mahomes"))
    assert has_number(_pi(0, "Real Zero"))                    # #0 has been legal since 2023
    assert not has_number(_pi(0, "P9"))                       # 08c's "nothing read"
    assert has_number(_pi(23, "P9"))                          # read, not on the roster
    assert not has_number(_pi(None, "P9"))


def test_a_named_p_player_keeps_his_roster_build():
    """apply_role_builds overwrote every name starting with P with its role's median."""
    merged = {1: _pi(15, "Patrick Mahomes", h=1.88, w=225.0), 2: _pi(0, "P2")}
    n = apply_role_builds(merged, {1: "QB", 2: "DL"})
    assert n == 1
    assert (merged[1].height_m, merged[1].weight_lb) == (1.88, 225.0)
    assert abs(merged[2].height_m - POSITION_BUILDS["DL"][0]) < 1e-9


def test_a_named_p_player_gets_his_roster_position():
    import pandas as pd
    roster = pd.DataFrame({"team": ["KC"], "full_name": ["Patrick Mahomes"], "position": ["QB"]})
    assert roles_from_roster({1: _pi(15, "Patrick Mahomes"), 2: _pi(0, "P2")}, roster) == {1: "QB"}


def test_two_overlapping_ids_named_patrick_mahomes_are_resolved():
    """exclusive_names skipped names starting with P, so Mahomes could be drawn twice."""
    merged = {1: _pi(15, "Patrick Mahomes"), 2: _pi(15, "Patrick Mahomes")}
    out, demoted = exclusive_names(merged, {1: (0, 600), 2: (100, 400)}, {1: 9, 2: 2})
    assert out[1].player == "Patrick Mahomes" and out[2].player == "P2"
    assert [g for g, *_ in demoted] == [2]


def test_a_real_number_zero_is_claimed_too():
    merged = {1: _pi(0, "Real Zero"), 2: _pi(0, "Real Zero")}
    out, _ = exclusive_names(merged, {1: (0, 600), 2: (100, 400)}, {1: 9, 2: 2})
    assert out[2].player == "P2"


def test_the_timeline_counts_a_named_number_zero(tmp_path):
    from nfl_gsplat.render.play_timeline import _named
    merged = {1: _pi(0, "Real Zero"), 2: _pi(0, "P2"), 3: _pi(15, "Patrick Mahomes")}
    with open(tmp_path / "identity_resolved.pkl", "wb") as fh:
        pickle.dump({"merged": merged}, fh)
    assert _named(tmp_path) == {1: True, 2: False, 3: True}


def test_no_reader_tests_placeholders_by_first_letter():
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    pat = re.compile(r"""startswith\(\s*["']P["']\s*\)""")
    hits = [str(p.relative_to(root)) for d in ("nfl_gsplat", "scripts") for p in (root / d).rglob("*.py")
            if pat.search(p.read_text(encoding="utf-8")) and p.name != "names.py"]
    assert hits == []
