"""Render profiles: a named look for 05k is data in configs/render_profiles.yaml, not shell (review V03, F02).

WHY. The site's three clips were made with flags the pipeline never passed (--shade, --sky, --pads,
--gait, --ball), and at stride 2, half the film's rate (V08). A profile names the whole look once, so
the pipeline, a person at the PC and a later before/after comparison all draw the same thing.

HOW. ``apply_profile(parser, name)`` reads the profile and sets the parser's DEFAULTS from it, so any
flag given on the command line still wins. Keys are argparse destinations (``eye_offset``, not
``--eye-offset``); an unknown key, a profile that does not exist or a value of the wrong kind fails
loudly instead of being ignored.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

PROFILES_FILE = Path(__file__).resolve().parents[2] / "configs" / "render_profiles.yaml"


def load_profiles(path: Path | str | None = None) -> dict:
    """``{name: {dest: value}}`` from the profiles YAML (keys starting with ``_`` are anchors, not profiles)."""
    import yaml

    p = Path(path) if path is not None else PROFILES_FILE
    if not p.exists():
        raise SetupError(f"render profiles file {p} not found (configs/render_profiles.yaml in the repo)")
    doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(doc, dict):
        raise SetupError(f"{p}: expected a mapping of profile name to settings")
    return {str(k): (v or {}) for k, v in doc.items() if not str(k).startswith("_")}


def profile_defaults(parser: argparse.ArgumentParser, name: str, path: Path | str | None = None) -> dict:
    """The validated ``{dest: value}`` of profile ``name`` for ``parser``."""
    profiles = load_profiles(path)
    if name not in profiles:
        raise SetupError(f"no render profile {name!r}; known: {', '.join(sorted(profiles)) or 'none'}")
    prof = profiles[name]
    if not isinstance(prof, dict):
        raise SetupError(f"render profile {name!r} must be a mapping of flag to value")
    actions = {a.dest: a for a in parser._actions if a.dest not in ("help",)}
    out = {}
    for key, val in prof.items():
        a = actions.get(key)
        if a is None:
            raise SetupError(f"render profile {name!r}: {key!r} is not a 05k option (use the argparse name, "
                             f"e.g. eye_offset for --eye-offset)")
        if isinstance(a, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
            if not isinstance(val, bool):
                raise SetupError(f"render profile {name!r}: {key} is a switch, give true or false, not {val!r}")
        elif a.nargs not in (None, "?"):
            if not isinstance(val, (list, tuple)):
                raise SetupError(f"render profile {name!r}: {key} takes a list, got {val!r}")
            n = a.nargs if isinstance(a.nargs, int) else None
            if n is not None and len(val) != n:
                raise SetupError(f"render profile {name!r}: {key} takes {n} values, got {len(val)}")
            val = [a.type(v) if a.type else v for v in val]
        elif a.type is not None and val is not None:
            try:
                val = a.type(val)
            except (TypeError, ValueError) as exc:
                raise SetupError(f"render profile {name!r}: {key}={val!r}: {exc}") from exc
        if a.choices is not None and val is not None and val not in a.choices:
            raise SetupError(f"render profile {name!r}: {key}={val!r} not one of {list(a.choices)}")
        out[key] = tuple(val) if isinstance(val, list) else val
    return out


def apply_profile(parser: argparse.ArgumentParser, argv=None) -> str | None:
    """Read ``--profile NAME`` (and ``--profiles-file``) from ``argv`` and set ``parser``'s defaults from it.
    Returns the profile's name, or None when none was asked for. Call before ``parser.parse_args(argv)``."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--profile", default=None)
    pre.add_argument("--profiles-file", type=Path, default=None)
    known, _ = pre.parse_known_args(argv)
    if not known.profile:
        return None
    parser.set_defaults(**profile_defaults(parser, known.profile, known.profiles_file))
    return known.profile
