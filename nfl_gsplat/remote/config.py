"""The laptop's ``remote.yaml`` and the play files in ``configs/plays/``."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from nfl_gsplat.errors import SetupError
from nfl_gsplat.settings import REPO_ROOT

REMOTE_YAML = REPO_ROOT / "remote.yaml"
PLAYS = REPO_ROOT / "configs" / "plays"

# The options scripts/pipeline_play.sh reads from its environment.
PLAY_OPTIONS = frozenset(
    "RED WHITE OFFENCE SEED_FROM GRID_PX KICKING ENDZONE_WEIGHT ONE_VIEW ENDZONE_TRACK CUT_TO_FRAME "
    "PAIR_ADDITIONS_ONLY FUSE FIT REFIT_EZ RENDER_ABS GAIT LIVE_LO END_LIVE".split())

_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]*")
_PC_PATH = re.compile(r"[A-Za-z0-9:/._-]+")          # passed on a remote command line: no spaces, no shell characters
_FOLDER = re.compile(r"[A-Za-z0-9_-]+")
_CLIP = re.compile(r"[^/\\:]+")


@dataclass(frozen=True)
class RemoteConfig:
    host: str               # the laptop's SSH name for the PC
    pc_root: str            # the folder the agent owns on the PC
    pc_python: str          # any Python 3.11 on the PC
    results_dir: Path       # where `fetch` puts results on the laptop
    results_url: str        # the repository the results are published to


@dataclass(frozen=True)
class Play:
    name: str
    game: str
    play: str
    sideline: str
    endzone: str
    los_yards: float
    from_paint: bool = False
    options: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def _mapping(path: Path, required: set[str], optional: set[str] = frozenset()) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SetupError(f"{path} must be a mapping of key: value.")
    unknown = sorted(str(k) for k in set(data) - required - optional)
    if unknown:
        raise SetupError(f"{path} has unknown keys {unknown}; the known ones are {sorted(required | optional)}.")
    missing = sorted(k for k in required if data.get(k) in (None, ""))
    if missing:
        raise SetupError(f"{path} is missing {missing}.")
    return data


def load_remote(path: Path = REMOTE_YAML) -> RemoteConfig:
    path = Path(path)
    if not path.is_file():
        raise SetupError(f"{path} does not exist: copy remote.example.yaml to remote.yaml and fill it in.")
    data = _mapping(path, set(RemoteConfig.__dataclass_fields__))
    for key, ok in (("host", _HOST), ("pc_root", _PC_PATH), ("pc_python", _PC_PATH)):
        if not ok.fullmatch(str(data[key])):
            raise SetupError(f"{path}: {key} = {data[key]!r} may not hold spaces or shell characters.")
    results = Path(str(data["results_dir"])).expanduser()
    return RemoteConfig(host=str(data["host"]), pc_root=str(data["pc_root"]).rstrip("/"),
                        pc_python=str(data["pc_python"]),
                        results_dir=results if results.is_absolute() else REPO_ROOT / results,
                        results_url=str(data["results_url"]))


def load_play(name: str, folder: Path = PLAYS) -> Play:
    path = Path(folder) / f"{name}.yaml"
    if not _FOLDER.fullmatch(name) or not path.is_file():
        known = sorted(p.stem for p in Path(folder).glob("*.yaml"))
        raise SetupError(f"no play called {name!r} in {folder}; the plays are {known}.")
    data = _mapping(path, {"game", "play", "sideline", "endzone", "los_yards"}, {"from_paint", "options"})
    for key, ok in (("game", _FOLDER), ("play", _FOLDER), ("sideline", _CLIP), ("endzone", _CLIP)):
        if not ok.fullmatch(str(data[key])) or str(data[key]) in (".", ".."):
            raise SetupError(f"{path}: {key} = {data[key]!r} must be a plain name, with no folder in it.")
    los = data["los_yards"]
    if isinstance(los, bool) or not isinstance(los, (int, float)):
        raise SetupError(f"{path}: los_yards = {los!r} must be a number.")
    options = data.get("options") or {}
    unknown = sorted(str(k) for k in set(options) - PLAY_OPTIONS)
    if unknown:
        raise SetupError(f"{path} has unknown options {unknown}; the known ones are {sorted(PLAY_OPTIONS)}.")
    return Play(name=name, game=str(data["game"]), play=str(data["play"]), sideline=str(data["sideline"]),
                endzone=str(data["endzone"]), los_yards=los, from_paint=bool(data.get("from_paint", False)),
                options={str(k): str(v) for k, v in options.items()})
