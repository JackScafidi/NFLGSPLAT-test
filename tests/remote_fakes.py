"""Stand-ins for the PC: the real agent, run in a temporary folder, with a fake pipeline."""
import json
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from nfl_gsplat.remote import inputs as inp
from nfl_gsplat.remote import snapshot as sn
from nfl_gsplat.remote.config import Play
from nfl_gsplat.remote.pc.store import Store
from nfl_gsplat.remote.transport import build_agent, check_remote, parse_reply
from nfl_gsplat.settings import load


def find_bash() -> str:
    """Git Bash on Windows (a bare `bash` there can be WSL's), else the system's."""
    for p in (r"C:\Program Files\Git\bin\bash.exe",):
        if Path(p).is_file():
            return p
    return shutil.which("bash")


def wait_for(ok, seconds: float = 30):
    end = time.monotonic() + seconds
    while not ok():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.05)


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

    def prepare(self) -> None:
        (self.root / "incoming").mkdir(parents=True, exist_ok=True)

    def put(self, local: Path, remote: str) -> None:
        shutil.copyfile(local, self.root / check_remote(remote))

    def get(self, remote: str, local: Path) -> None:
        shutil.copyfile(self.root / check_remote(remote), local)


# Stages one, two, hifi. Files beside the run folder hold or fail a stage.
PIPELINE = """\
#!/bin/bash
P="$1"; G="$(dirname "$P")"; mkdir -p "$P"
printf '%s\\n' "$@" > "$P/args.txt"
env > "$P/env.txt"
cp label.txt "$P/label.txt"
rm -f "$P/saw_pic.txt"; [ -f art/pic.png ] && touch "$P/saw_pic.txt"
for s in one two hifi; do
  [ -f "$P/.done_$s" ] && continue
  echo "stage $s"; echo "$s" >> "$P/ran.txt"
  [ -f "$G/fail_$s" ] && { echo "FAILED at $s"; exit 1; }
  while [ -f "$G/hold_$s" ]; do echo beat >> "$P/beats.txt"; sleep 0.05; done
  if [ "$s" = hifi ]; then
    mkdir -p "$P/render_hifi" "$NFLG_DIAG_DIR"
    echo frame > "$P/render_hifi/frame_00001.png"
    echo footage render > "$P/render_hifi/play.mp4"
    echo tracks > "$P/tracks.parquet"
    echo cams > "$P/cameras.npz"
    cp report.json "$NFLG_DIAG_DIR/$(basename "$P")_latest_plausibility.json"
  fi
  touch "$P/.done_$s"
done
echo "PLAY DONE"
"""

# Stands in for scripts/05k_render_hifi.py: a real, tiny video when ffmpeg is here.
RENDER = """import subprocess, sys
from pathlib import Path
import imageio_ffmpeg
a = sys.argv
out = Path(a[a.index("--out-dir") + 1])
if (out.parent.parent / "fail_public").exists():
    sys.exit(3)
out.mkdir(parents=True, exist_ok=True)
(out / "frame_00001.png").write_bytes(b"frame")
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                "color=c=green:s=64x36:d=0.2", "-pix_fmt", "yuv420p", str(out / "play.mp4")], check=True)
print("timeline: 1 frame")
if Path("say_footage.txt").exists():
    print("field from footage: x.npz")
"""
# The worker asks the PC's Python for ffmpeg; the fake answers with this machine's.
FFMPEG = f"def get_ffmpeg_exe():\n    return {shutil.which('ffmpeg')!r}\n"

REPORT = {"tag": "latest", "play": "play_001__x", "ids_drawn": 22, "body_frames": 100,
          "hops": {"full": 1, "live": 0, "worst_live": [{"pid": 3}]},
          "census": {"live": 0.5, "full": 0.7, "live_teams": {"KC": 11}},
          "steps": {"full_over_step": 2, "worst": [{"pid": 4, "frame": 9}]}}


class FakeRun:
    """A laptop checkout with the fake pipeline, and everything one run needs."""

    def __init__(self, tmp_path: Path, pc: Store, t: LocalTransport):
        self.pc, self.t = pc, t
        self.repo = tmp_path / "laptop-repo"
        self.data = tmp_path / "laptop-data"
        self.repo.mkdir()
        self._git("init", "-q", "-b", "main")
        self._git("config", "user.name", "t")
        self._git("config", "user.email", "t@example.invalid")
        for rel, text in {"scripts/pipeline_play.sh": PIPELINE, "scripts/05k_render_hifi.py": RENDER,
                          "imageio_ffmpeg.py": FFMPEG,
                          "label.txt": "committed\n", "report.json": json.dumps(REPORT),
                          ".gitattributes": "* text=auto eol=lf\n*.png binary\n", ".gitignore": "*.pt\n"}.items():
            self.edit(rel, text)
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "first")
        (tmp_path / "listing.yaml").write_text("[]")
        self.listing = tmp_path / "listing.yaml"
        self.settings = load(environ={"NFLG_DATA_ROOT": str(self.data)}, local_yaml=tmp_path / "none.yaml")
        self.put_input("all22/g/s.mp4", b"side")
        self.put_input("all22/g/e 1.mp4", b"end")
        self.game = Path(pc.settings["data_root"]) / "all22" / "g"
        self.game.mkdir(parents=True, exist_ok=True)

    def _git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def edit(self, rel: str, data: str | bytes) -> None:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode() if isinstance(data, str) else data)

    def put_input(self, rel: str, data: bytes) -> None:
        p = self.data / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def hold(self, stage): (self.game / f"hold_{stage}").touch()
    def release(self, stage): (self.game / f"hold_{stage}").unlink(missing_ok=True)
    def fail(self, stage): (self.game / f"fail_{stage}").touch()
    def unfail(self, stage): (self.game / f"fail_{stage}").unlink()

    def play(self, options: dict | None = None) -> Play:
        return Play("fake-play", "g", "play_001", "s.mp4", "e 1.mp4", 24, True,
                    {"RED": "KC"} if options is None else options)

    def request(self, again: bool = False, shutdown_after: bool = False, **play) -> dict:
        """What `remote run` sends, after sending the snapshot and inputs."""
        snap = sn.make(self.repo)
        items = inp.collect(self.play(**play), snap, self.settings, self.repo, listing=self.listing)
        inp.send_bundle(self.t, self.repo, snap)
        inp.send(self.t, items, lambda i: inp.local_path(i, self.settings, self.repo))
        return {"play": self.play(**play).as_dict(), "snapshot": snap.sha, "base": snap.base,
                "changed": list(snap.changed), "inputs": [asdict(i) for i in items],
                "attachments": [asdict(a) for a in snap.attachments], "patch": sn.patch(self.repo, snap),
                "listing": inp.globs(self.listing), "again": again, "shutdown_after": shutdown_after}

    def start(self, **kw) -> str:
        if self.pc.is_locked("gpu"):                # inputs are not sent under a running job; ask to start anyway
            snap = sn.make(self.repo)
            return self.t.call("start", {"play": self.play().as_dict(), "snapshot": snap.sha, "base": snap.base,
                                         "changed": [], "inputs": [], "attachments": [], "patch": "", "listing": [],
                                         "again": True, "shutdown_after": False})["job"]
        return self.t.call("start", self.request(**kw))["job"]

    def finish(self, job: str) -> dict:
        wait_for(lambda: self.pc.read_job(job)["state"] != "running", 60)
        wait_for(lambda: not self.pc.is_locked("gpu"))
        return self.pc.read_job(job)

    def log(self, job: dict) -> str:
        return (self.pc.root / "jobs" / job["id"] / "log.txt").read_text(encoding="utf-8", errors="replace")

    def beats(self, job: str) -> int:
        f = Path(self.pc.read_job(job)["run_dir"]) / "beats.txt"
        return f.stat().st_size if f.exists() else 0

    def assert_silent(self, job: str) -> None:
        """Nothing of the pipeline is left running."""
        time.sleep(0.5)
        before = self.beats(job)
        time.sleep(0.5)
        assert self.beats(job) == before > 0

    def cleanup(self) -> None:
        for f in self.game.glob("hold_*"):
            f.unlink()
        for job in self.pc.jobs():
            if job["state"] == "running" and self.pc.is_locked("gpu"):
                (self.pc.root / "jobs" / job["id"] / "stop").touch()
        wait_for(lambda: not self.pc.is_locked("gpu"), 60)
