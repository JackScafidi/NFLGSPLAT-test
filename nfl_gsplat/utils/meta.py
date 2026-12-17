"""Per-play metadata (``meta.yaml``) — fps + teams + optional gsis play id.

One ``meta.yaml`` lives in each play folder
(``data/{season}/week_NN/{matchup}/play_NNN/meta.yaml``). Season/week/teams are
also encoded in the path, but this file is the authoritative record and carries
``fps`` and ``gsis_play_id``, which the path does not. Replaces the old
``plays.yaml`` frame-window manifest (plays are now standalone clips).

Schema::

    season: 2024
    week: 1
    home_team: ATL
    away_team: "NO"      # quote abbreviations: bare NO/ON/NA parse as booleans
    coloured_kit: ATL    # optional; team wearing the coloured kit (other wears white)
    offence: ATL         # optional; the team with the ball on this play (home_team or away_team)
    fps: 30.0
    gsis_play_id: 36     # optional; nflverse participation alignment only
    endzone_prior:        # optional; required for --mode identity-endzone
      x_range: [-150, -60]
      y_range: [-15, 15]
      z_range: [10, 60]
      focal_range: [1500, 3500]
    endzone_anchor:        # optional; read off the mosaic diag PNG (--mode mosaic-endzone)
      lines:
        - {point_px: [120, 340], world_x_m: -18.288}
        - {point_px: [520, 340], world_x_m: 0.0}
"""
from __future__ import annotations

import argparse
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

from omegaconf import OmegaConf

from nfl_gsplat.errors import SetupError


@dataclass(frozen=True)
class CalibHint:
    ref_frame: int
    ref_x: float
    yard: int
    side: str          # home | away | mid
    increasing: str    # left | right (image direction yards increase)


@dataclass(frozen=True)
class PlayMeta:
    season: str
    week: int
    home_team: str
    away_team: str
    fps: float
    gsis_play_id: str | None = None
    calib_hints: dict[str, CalibHint] = field(default_factory=dict)
    endzone_prior: dict | None = None
    endzone_anchor: dict | None = None
    coloured_kit: str | None = None
    offence: str | None = None      # the team with the ball; no default, the owner fills it in per play

    @property
    def teams(self) -> tuple[str, str]:
        return (self.home_team, self.away_team)

    @property
    def game_teams(self) -> tuple[str, str]:
        return self.teams

    @property
    def white_kit(self) -> str:
        """Team code wearing the white kit."""
        if self.coloured_kit is None:
            raise SetupError(
                "coloured_kit is not set; set coloured_kit: in the play's meta.yaml "
                f"({self.home_team!r} or {self.away_team!r})."
            )
        if self.coloured_kit == self.home_team:
            return self.away_team
        if self.coloured_kit == self.away_team:
            return self.home_team
        raise SetupError(
            f"coloured_kit {self.coloured_kit!r} must be {self.home_team!r} or {self.away_team!r}."
        )

    def kit_team(self, coloured: bool) -> str:
        """Team code wearing the coloured (True) or white (False) kit."""
        white = self.white_kit
        return str(self.coloured_kit) if coloured else white


def load_meta(path) -> PlayMeta:
    """Load + validate a play's ``meta.yaml`` (fail-loud per project philosophy)."""
    path = Path(path)
    if not path.exists():
        raise SetupError(
            f"play meta.yaml missing at {path}. Create it (season/week/home_team/"
            "away_team/fps) — see SETUP.md §5. Use scripts/new_play.py to scaffold one."
        )
    raw = OmegaConf.to_container(OmegaConf.load(str(path)), resolve=True)
    if not isinstance(raw, dict):
        raise SetupError(f"{path}: expected a mapping of meta fields.")
    for key in ("season", "week", "home_team", "away_team"):
        if key not in raw:
            raise SetupError(f"{path}: meta.{key} is required.")
    # YAML 1.1 coerces NO / NA / ON / yes / off to booleans — a footgun for team
    # abbreviations like "NO" (New Orleans). Fail loud and tell the user to quote.
    for key in ("home_team", "away_team"):
        if isinstance(raw[key], bool):
            raise SetupError(
                f"{path}: meta.{key} parsed as a boolean — quote the abbreviation "
                f'(e.g. {key}: "NO") so YAML keeps it a string.'
            )
    home_team = str(raw["home_team"])
    away_team = str(raw["away_team"])
    raw_ck = raw.get("coloured_kit")
    coloured_kit: str | None = None
    if raw_ck is not None:
        if isinstance(raw_ck, bool):
            raise SetupError(
                f"{path}: meta.coloured_kit parsed as a boolean — quote the abbreviation "
                '(e.g. coloured_kit: "NO") so YAML keeps it a string.'
            )
        coloured_kit = str(raw_ck)
        if coloured_kit not in (home_team, away_team):
            raise SetupError(
                f"{path}: meta.coloured_kit must be {home_team!r} or {away_team!r}, "
                f"got {coloured_kit!r}."
            )
    raw_off = raw.get("offence")
    offence: str | None = None
    if raw_off is not None:
        if isinstance(raw_off, bool):
            raise SetupError(
                f"{path}: meta.offence parsed as a boolean — quote the abbreviation "
                '(e.g. offence: "NO") so YAML keeps it a string.'
            )
        offence = str(raw_off)
        if offence not in (home_team, away_team):
            raise SetupError(
                f"{path}: meta.offence must be {home_team!r} or {away_team!r}, "
                f"got {offence!r}."
            )
    gsis = raw.get("gsis_play_id")
    hints: dict[str, CalibHint] = {}
    raw_hints = raw.get("calib_hints") or {}
    for cam, h in raw_hints.items():
        side = str(h["side"])
        inc = str(h["increasing"])
        yard = int(h["yard"])
        if side not in ("home", "away", "mid"):
            raise SetupError(f"{path}: calib_hints.{cam}.side must be home/away/mid, got {side!r}.")
        if inc not in ("left", "right"):
            raise SetupError(f"{path}: calib_hints.{cam}.increasing must be left/right, got {inc!r}.")
        if side == "mid":
            yard = 50
        elif yard < 5 or yard > 45 or yard % 5 != 0:
            raise SetupError(f"{path}: calib_hints.{cam}.yard {yard} invalid (5..45 step 5, or mid=50).")
        hints[str(cam)] = CalibHint(
            ref_frame=int(h["ref_frame"]), ref_x=float(h["ref_x"]),
            yard=yard, side=side, increasing=inc,
        )
    endzone_prior: dict | None = None
    raw_ep = raw.get("endzone_prior")
    if raw_ep is not None:
        endzone_prior = {}
        for key in ("x_range", "y_range", "z_range", "focal_range"):
            if key not in raw_ep:
                raise SetupError(f"{path}: endzone_prior.{key} is required.")
            vals = list(raw_ep[key])
            if len(vals) != 2:
                raise SetupError(
                    f"{path}: endzone_prior.{key} must be a 2-element [min, max] "
                    f"list, got {vals!r}."
                )
            endzone_prior[key] = [float(v) for v in vals]
    endzone_anchor: dict | None = None
    raw_ea = raw.get("endzone_anchor")
    if raw_ea is not None:
        lines = raw_ea.get("lines") if isinstance(raw_ea, dict) else None
        if lines is None:
            raise SetupError(
                f"{path}: endzone_anchor.lines is required (a list of exactly "
                "two {point_px, world_x_m} entries naming the outermost yard lines)."
            )
        if len(lines) != 2:
            raise SetupError(
                f"{path}: endzone_anchor.lines must have exactly TWO entries "
                f"(the outermost detected yard lines), got {len(lines)}."
            )
        parsed_lines = []
        for entry in lines:
            if "point_px" not in entry or "world_x_m" not in entry:
                raise SetupError(
                    f"{path}: each endzone_anchor.lines entry needs point_px "
                    "and world_x_m."
                )
            pt = list(entry["point_px"])
            if len(pt) != 2:
                raise SetupError(
                    f"{path}: endzone_anchor.lines[].point_px must be [x, y], "
                    f"got {pt!r}."
                )
            parsed_lines.append({
                "point_px": [float(pt[0]), float(pt[1])],
                "world_x_m": float(entry["world_x_m"]),
            })
        endzone_anchor = {"lines": parsed_lines}
    return PlayMeta(
        season=str(raw["season"]),
        week=int(raw["week"]),
        home_team=home_team,
        away_team=away_team,
        fps=float(raw.get("fps", 30.0)),
        gsis_play_id=str(gsis) if gsis is not None else None,
        calib_hints=hints,
        endzone_prior=endzone_prior,
        endzone_anchor=endzone_anchor,
        coloured_kit=coloured_kit,
        offence=offence,
    )


def load_play_meta(play_dir: Path | str) -> PlayMeta:
    """Load and validate ``meta.yaml`` inside a play folder."""
    return load_meta(Path(play_dir) / "meta.yaml")


def shell_exports(meta: PlayMeta) -> list[str]:
    """``export`` lines for bash."""
    pairs = [
        ("NFLG_SEASON", meta.season),
        ("NFLG_WEEK", meta.week),
        ("NFLG_HOME", meta.home_team),
        ("NFLG_AWAY", meta.away_team),
        ("NFLG_FPS", meta.fps),
    ]
    if meta.coloured_kit is not None:
        pairs.extend([
            ("NFLG_COLOURED_KIT", meta.coloured_kit),
            ("NFLG_WHITE_KIT", meta.white_kit),
        ])
    if meta.offence is not None:
        pairs.append(("NFLG_OFFENCE", meta.offence))
    return [f"export {name}={shlex.quote(str(value))}" for name, value in pairs]


def main(argv=None) -> None:
    """Print play metadata for humans or as bash ``export`` lines."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("play_dir", help="play folder containing meta.yaml")
    ap.add_argument("--shell", action="store_true", help="print play metadata as bash export lines")
    args = ap.parse_args(argv)
    try:
        meta = load_play_meta(args.play_dir)
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None
    if args.shell:
        print("\n".join(shell_exports(meta)))
        return
    rows = [
        ("season", meta.season),
        ("week", meta.week),
        ("home_team", meta.home_team),
        ("away_team", meta.away_team),
        ("fps", meta.fps),
        ("coloured_kit", meta.coloured_kit or "(not set)"),
        ("white_kit", meta.white_kit if meta.coloured_kit is not None else "(not set)"),
        ("gsis_play_id", meta.gsis_play_id or "(not set)"),
    ]
    for key, value in rows:
        print(f"{key:<15}{value}")


if __name__ == "__main__":
    main()
