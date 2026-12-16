"""The team and identity of a fragment cut off a global id (08t, 08u).

A fragment is a different man from the id it was cut from, so it starts UNNAMED, as 08c leaves an id
whose number it cannot name: jersey 0, player ``P<id>``, the default build. Its team comes from its own
kit: ``kit_margin`` is the signed saturation margin per detection (positive is the coloured kit), and
the game's teams say which team wears which kit -- the same ``--teams`` and ``--saturated`` as 08c.

Until 2026-12 08t and 08u mapped the coloured kit to KC and the white to BAL (play 1's teams) and copied
the head's identity with the team swapped: on any other game 08t cut every same-team tail as CROSS-TEAM,
and every fragment carried the head player's number, name and height.
"""
from __future__ import annotations

import numpy as np

from nfl_gsplat.errors import SetupError
from nfl_gsplat.identity.merge_cameras import PlayerIdentity

UNNAMED_HEIGHT_M: float = 1.85     # 08c's build for an id it cannot name
UNNAMED_WEIGHT_LB: float = 0.0


def kit_teams(teams: str, saturated: str) -> tuple[str, str]:
    """``(coloured kit's team, white kit's team)`` from ``--teams A,B`` and ``--saturated A``. Fails loudly
    unless ``teams`` names two different teams and ``saturated`` is one of them."""
    names = [t.strip() for t in str(teams).split(",") if t.strip()]
    if len(names) != 2 or names[0] == names[1]:
        raise SetupError(f"--teams {teams!r} must name the game's two teams, e.g. --teams KC,BAL")
    sat = str(saturated).strip()
    if sat not in names:
        raise SetupError(f"--saturated {saturated!r} is not one of --teams {names}: name the team in the "
                         f"coloured kit, e.g. --teams KC,BAL --saturated KC (pipeline_play.sh passes RED)")
    return sat, [t for t in names if t != sat][0]


def team_from_kit(rows, saturated: str, white: str, min_rows: int = 4):
    """The team of ``rows`` by their ``kit_margin`` majority (positive = the coloured kit), or ``None`` when
    the column is absent or fewer than ``min_rows`` margins are finite."""
    if "kit_margin" not in rows.columns:
        return None
    mg = rows["kit_margin"].to_numpy(float)
    mg = mg[np.isfinite(mg)]
    if len(mg) < min_rows:
        return None
    return saturated if float(np.mean(mg > 0)) > 0.5 else white


def unnamed_identity(gid: int, team: str) -> PlayerIdentity:
    """A fresh id's identity: unnamed (``P<id>``, jersey 0, 08c's default build), in ``team``."""
    gid = int(gid)
    return PlayerIdentity(jersey=0, player=f"P{gid}", team=team, height_m=UNNAMED_HEIGHT_M,
                          weight_lb=UNNAMED_WEIGHT_LB, tracks={"sideline": gid, "endzone": gid})
