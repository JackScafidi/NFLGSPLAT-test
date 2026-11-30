"""Stand-ins for the PC: the real agent, run in a temporary folder."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from nfl_gsplat.remote.pc.store import Store
from nfl_gsplat.remote.transport import build_agent, check_remote, parse_reply


def find_bash() -> str:
    """Git Bash on Windows (a bare `bash` there can be WSL's), else the system's."""
    for p in (r"C:\Program Files\Git\bin\bash.exe",):
        if Path(p).is_file():
            return p
    return shutil.which("bash")


def fake_pc(tmp_path: Path, **settings) -> Store:
    root = tmp_path / "pc"
    for d in ("incoming", "jobs"):
        (root / d).mkdir(parents=True)
    (root / "pc.json").write_text(json.dumps({
        "data_root": str(tmp_path / "pc-data"), "third_party": str(tmp_path / "pc-third"),
        "python_nflgsplat": sys.executable, "python_smplx": sys.executable,
        "bash": find_bash(), "git": shutil.which("git"), "results_url": None, "deploy_key": None,
        "min_free_gb": 0, "shutdown_cmd": [sys.executable, "-c", "pass"], **settings}))
    build_agent(root / "agent.pyz")
    return Store(root)


class LocalTransport:
    """The same three operations as SshTransport, on this machine."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.agent = self.root / "agent.pyz"

    def call(self, command: str, payload: dict | None = None) -> dict:
        r = subprocess.run([sys.executable, str(self.agent), command], input=json.dumps(payload or {}).encode(),
                           capture_output=True)
        return parse_reply(command, r)

    def put(self, local: Path, remote: str) -> None:
        shutil.copyfile(local, self.root / check_remote(remote))

    def get(self, remote: str, local: Path) -> None:
        shutil.copyfile(self.root / check_remote(remote), local)
