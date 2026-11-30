"""The disconnect gate: no remote result counts until every case passes.

A small stand-in project, with no footage, goes through the real path:
snapshot, transfer, detached job, public render, publish. The owner
disconnects the laptop in different ways; ``judge`` compares what the jobs
left with runs that stayed connected.
"""
from __future__ import annotations

import math
import os
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from nfl_gsplat import settings as st
from nfl_gsplat.errors import SetupError

KINDS = ("fake", "gpu")
SECONDS = 45                    # for each of the four stages: time to disconnect early, and again mid-run
TOLERANCE = 1e-4                # of a GPU result, when the connected runs agree more closely than this
EXTRA_FILES: dict[str, str] = {}
_STANDIN = Path(__file__).resolve().parent / "standin"
_CLIPS = ("sideline.mp4", "endzone.mp4")
_WHO = {f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER")
        for k, v in (("NAME", "nflg-gate"), ("EMAIL", "gate@nflg.invalid"), ("DATE", "2026-01-01T00:00:00Z"))}

CASES = {
    "connected": "Leave this window open and the laptop on until it ends: `remote logs -f` follows it.",
    "connected-2": "Leave this window open and the laptop on until it ends: `remote logs -f` follows it.",
    "window-early": "Within 15 seconds, close this window.",
    "window-mid": "Run `remote logs -f`, and close that window about 90 seconds from now.",
    "network-early": "Within 15 seconds, turn the laptop's Wi-Fi off (airplane mode). Leave it off for 4 minutes.",
    "network-mid": "About 90 seconds from now, turn the laptop's Wi-Fi off (airplane mode). Leave it off for 3 minutes.",
    "shutdown-early": "Within 15 seconds, shut the laptop down. Leave it off for 4 minutes.",
    "shutdown-mid": "About 90 seconds from now, shut the laptop down. Leave it off for 3 minutes.",
    "power": "About 90 seconds from now, switch the PC's plug off. Later: plug on, then the same command with --resume.",
}
_JUDGED = {"fake": [c for c in CASES if c not in ("connected-2", "power")], "gpu": [c for c in CASES if c != "power"]}


# --- the stand-in project ---

def files(kind: str) -> dict[str, str]:
    def text(path: Path) -> str:
        return path.read_text(encoding="utf-8").replace("\r\n", "\n")

    return {"scripts/pipeline_play.sh": text(_STANDIN / "pipeline_play.sh"),
            "scripts/05k_render_hifi.py": text(_STANDIN / "render.py"), "stage.py": text(_STANDIN / "stage.py"),
            "kind.txt": f"{kind}\n", "seconds.txt": f"{SECONDS}\n", ".gitattributes": "* text=auto eol=lf\n",
            # The project's own: the run checkout is shared, and weights downloaded there are ignored files.
            ".gitignore": text(st.REPO_ROOT / ".gitignore"), **EXTRA_FILES}


def _git(repo: Path, *args: str) -> None:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    r = subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=repo, capture_output=True, env={**clean, **_WHO})
    if r.returncode:
        raise SetupError(f"git {args[0]} failed for the stand-in: {r.stderr.decode(errors='replace').strip()}")


@dataclass
class Project:
    repo: Path
    settings: st.Settings
    plays: Path
    listing: Path
    play: str


@contextmanager
def project(kind: str, case: str) -> Iterator[Project]:
    """The stand-in project, its clips (a few bytes, not video) and its play file, in a temporary folder."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        repo, data, plays = root / "repo", root / "data", root / "plays"
        for rel, text in files(kind).items():
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode())
        _git(repo, "init", "-q")
        _git(repo, "config", "core.autocrlf", "false")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "--no-verify", "-m", "stand-in")
        clips = data / "all22" / "standin"
        clips.mkdir(parents=True)
        for name in _CLIPS:
            (clips / name).write_bytes(b"stand-in, not video\n")
        plays.mkdir()
        name = f"gate-{kind}-{case}"
        (plays / f"{name}.yaml").write_text(f"game: standin\nplay: {kind}\nsideline: {_CLIPS[0]}\nendzone: {_CLIPS[1]}\n"
                                            "los_yards: 0\n", encoding="utf-8")
        listing = root / "listing.yaml"
        listing.write_text("[]\n", encoding="utf-8")
        yield Project(repo, st.load(environ={"NFLG_DATA_ROOT": str(data)}, local_yaml=root / "none.yaml"), plays,
                      listing, name)


# --- judging ---

@dataclass
class Row:
    kind: str
    case: str
    job: str
    verdict: str


def _close(value, base: list[float]) -> bool:
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return False
    slack = max(max(base) - min(base), TOLERANCE * max(abs(b) for b in base))
    return min(base) - slack <= value <= max(base) + slack


def judge(jobs: list[dict], value: Callable[[dict], object]) -> tuple[list[Row], bool]:
    """A verdict for every case, from the newest job of each. ``value`` reads a finished job's result."""
    newest: dict[str, dict] = {}
    for j in sorted(jobs, key=lambda j: j["id"]):
        newest[j["play"]] = j

    def ended_badly(j: dict) -> str | None:
        if j["state"] != "done":
            return j["state"]
        return None if j.get("published") else "not published"

    rows = []
    for kind in KINDS:
        base_cases = [c for c in _JUDGED[kind] if c.startswith("connected")]
        bases = [newest.get(f"gate-{kind}-{c}") for c in base_cases]
        ready = all(j is not None and not ended_badly(j) for j in bases)
        base = [value(j) for j in bases] if ready else []
        if kind == "gpu" and not all(isinstance(v, (int, float)) and math.isfinite(v) for v in base):
            ready = False
        for case in _JUDGED[kind]:
            j = newest.get(f"gate-{kind}-{case}")
            if j is None:
                verdict = "not run"
            elif bad := ended_badly(j):
                verdict = f"FAIL: {bad}"
            elif not ready:
                verdict = "waiting for the connected run"
            elif kind == "fake":
                verdict = "pass" if value(j) is not None and value(j) == base[0] else "FAIL: its result differs"
            else:
                verdict = "pass" if _close(value(j), base) else "FAIL: its result differs"
            rows.append(Row(kind, case, j["id"] if j else "", verdict))
    return rows, all(r.verdict == "pass" for r in rows)
