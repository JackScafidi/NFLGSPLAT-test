"""Reaching the PC: run an agent command, put a file, get a file.

Also builds ``agent.pyz``, the one file the PC needs.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path
from typing import Protocol

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote.config import RemoteConfig

PC_SOURCE = Path(__file__).resolve().parent / "pc"
_REMOTE = re.compile(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*")
_MAIN = "from nflg_pc.agent import main\n\nraise SystemExit(main())\n"


class Unreachable(SetupError):
    """The PC does not answer: off, still booting, or off the network."""


class Transport(Protocol):
    def call(self, command: str, payload: dict | None = None) -> dict: ...
    def put(self, local: Path, remote: str) -> None: ...
    def get(self, remote: str, local: Path) -> None: ...
    def prepare(self) -> None: ...


# --- the agent file ---

def _sources(source: Path) -> dict[str, bytes]:
    return {f.name: f.read_bytes().replace(b"\r\n", b"\n") for f in sorted(Path(source).glob("*.py"))}


def agent_version(source: Path = PC_SOURCE) -> str:
    h = hashlib.sha256()
    for name, data in _sources(source).items():
        h.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return h.hexdigest()


def build_agent(out: Path, source: Path = PC_SOURCE) -> str:
    """Write agent.pyz; the same sources always give the same bytes. Returns its version."""
    version = agent_version(source)
    files = {"__main__.py": _MAIN.encode(), "nflg_pc/VERSION": version.encode(),
             **{f"nflg_pc/{n}": d for n, d in _sources(source).items() if n != "__main__.py"}}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), data)
    return version


# --- talking to it ---

def check_remote(remote: str) -> str:
    if not _REMOTE.fullmatch(remote) or ".." in remote.split("/"):
        raise SetupError(f"{remote!r} is not a plain path inside the PC's remote-run folder.")
    return remote


def parse_reply(command: str, r: subprocess.CompletedProcess) -> dict:
    lines = r.stdout.decode(errors="replace").strip().splitlines()
    try:
        reply = json.loads(lines[-1])
        ok = reply["ok"]
    except (IndexError, ValueError, KeyError, TypeError):
        detail = r.stderr.decode(errors="replace").strip().splitlines()
        raise SetupError(f"the PC's agent did not answer {command!r} ({detail[-1] if detail else 'no output'}). "
                         "Run `remote install`, then try again.") from None
    if not ok:
        raise SetupError(reply.get("error", f"the PC's agent refused {command!r}."))
    return reply


def require_agent(t: Transport) -> dict:
    """The PC must run the same agent the laptop's code describes."""
    r = t.call("hello")
    if r["version"] != agent_version():
        raise SetupError("the PC's agent differs from this code: run `remote install`, then try again.")
    return r


class SshTransport:
    def __init__(self, cfg: RemoteConfig):
        self.cfg = cfg

    def _run(self, argv: list[str], **kw) -> subprocess.CompletedProcess:
        r = subprocess.run(argv, capture_output=True, **kw)
        # ssh uses 255 for its own failures; scp passes them on as 255 or 1.
        err = r.stderr.decode(errors="replace").strip()
        if r.returncode in (1, 255):
            low = err.lower()
            if "host key verification failed" in low or "permission denied (" in low or "too many authentication" in low:
                raise SetupError(f"the PC refused the login ({err.splitlines()[-1]}). Run `ssh {self.cfg.host}` once "
                                 "by hand: check the fingerprint, and that the key is loaded in ssh-agent.")
            if r.returncode == 255 or "lost connection" in low or "connection closed" in low:
                raise Unreachable(f"the PC does not answer ({err.splitlines()[-1] if err else 'no reason given'}). "
                                  "Is the plug on, and Tailscale connected on both?")
        return r

    def call(self, command: str, payload: dict | None = None) -> dict:
        # cmd.exe runs this on the PC, so the paths take backslashes.
        line = f"{self.cfg.pc_python} {self.cfg.pc_root}/agent.pyz".replace("/", "\\") + f" {command}"
        r = self._run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", self.cfg.host, line],
                      input=json.dumps(payload or {}).encode())
        return parse_reply(command, r)

    def prepare(self) -> None:
        """Make the agent's folder, before there is an agent."""
        python = self.cfg.pc_python.replace("/", "\\")
        line = python + f""" -c "import os; os.makedirs('{self.cfg.pc_root}/incoming', exist_ok=True)\""""
        r = self._run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", self.cfg.host, line],
                      stdin=subprocess.DEVNULL)
        if r.returncode:
            raise SetupError(f"could not make {self.cfg.pc_root} on the PC with {self.cfg.pc_python} "
                             f"({r.stderr.decode(errors='replace').strip()}); check both in remote.yaml.")

    def _scp(self, argv: list[str], cwd: Path) -> None:
        r = self._run(["scp", "-B", "-q", "-o", "ConnectTimeout=10", *argv], cwd=cwd)
        if r.returncode:
            raise SetupError(f"copying failed: {r.stderr.decode(errors='replace').strip()}")

    def put(self, local: Path, remote: str) -> None:
        # From the file's own folder, so a drive letter is not read as a host.
        local = Path(local).resolve()
        self._scp([f"./{local.name}", f"{self.cfg.host}:{self.cfg.pc_root}/{check_remote(remote)}"], local.parent)

    def get(self, remote: str, local: Path) -> None:
        local = Path(local).resolve()
        self._scp([f"{self.cfg.host}:{self.cfg.pc_root}/{check_remote(remote)}", f"./{local.name}"], local.parent)
