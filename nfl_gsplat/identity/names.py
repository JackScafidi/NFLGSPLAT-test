"""Which ids carry a roster name, and which carry a number.

An id 08c could not name gets the placeholder ``P<id>`` (``P17``). Every reader
used to test that with ``str(player).startswith("P")``, which also matches
Patrick Mahomes, Patrick Ricard, Parker Washington and every other real name
starting with P. So those players were counted as unnamed by 08c, given their
formation role's median build over their roster height and weight by 08n
(``identity.roles.apply_role_builds``), left out of the one-name-one-avatar
check (``identity.exclusive``), and drawn with no number by 05k.

The jersey field holds 0 both for "no number read" (08c writes ``max(read, 0)``
and the exclusivity demotion writes 0) and for a real #0, which the NFL has
allowed since 2023 (the 2023 rule change on jersey numbers). A 0 counts as a
number only on a named id; 0 on a placeholder is "no number", as before.
"""
from __future__ import annotations

import re

_PLACEHOLDER = re.compile(r"P\d+")


def is_placeholder(name) -> bool:
    """True for 08c's ``P<digits>`` and for no name at all."""
    if name is None:
        return True
    s = str(name).strip()
    return not s or _PLACEHOLDER.fullmatch(s) is not None


def is_named(ident) -> bool:
    """The identity carries a roster name."""
    return not is_placeholder(getattr(ident, "player", None))


def has_number(ident) -> bool:
    """The identity carries a jersey number: any positive one, or 0 on a named id."""
    j = getattr(ident, "jersey", None)
    if j is None:
        return False
    try:
        j = int(j)
    except (TypeError, ValueError):
        return False
    return j > 0 or (j == 0 and is_named(ident))
