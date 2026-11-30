"""One job, from checkout to the end, in a process of its own."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import time
import traceback
from pathlib import Path

from . import launch, publish, results
from .jobs import PLAY_OPTIONS, REFUSED, now
from .receive import git, remove_tree, sha256_file
from .store import AgentError, Store, read_json, write_json

PIPELINE = "scripts/pipeline_play.sh"
_POLL = 0.25


class Stopped(Exception):
    """The owner asked for the job to stop."""


class StageFailed(AgentError):
    """A command the job ran exited with an error."""

    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


def checkout(store: Store, job: dict) -> Path:
    """The one run checkout, at the job's snapshot, with its attachments."""
    tree = store.root / "checkout"
    tree.mkdir(parents=True, exist_ok=True)
    placed = store.root / "placed.json"
    with contextlib.suppress(OSError, ValueError):              # absent, or cut short by a power cut
        for rel in read_json(placed):
            (tree / rel).unlink(missing_ok=True)
    sha, git_dir = job["snapshot"], tree / ".git"
    # Named outright: with a broken .git, Git would climb to a repository above and reset that one.
    env = {"GIT_DIR": str(git_dir), "GIT_WORK_TREE": str(tree)}

    def update() -> None:
        (git_dir / "index.lock").unlink(missing_ok=True)        # ours alone: the gpu lock is held
        if not git_dir.is_dir():
            git(store, tree, "init", "-q", env=env)
            git(store, tree, "config", "core.longpaths", "true", env=env)
        git(store, tree, "fetch", "-q", "--no-tags", str(store.root / "code.git"), f"refs/snapshots/{sha}", env=env)
        git(store, tree, "checkout", "-q", "--detach", "--force", sha, env=env)
        git(store, tree, "clean", "-fdq", env=env)              # not -x: downloaded weights are ignored files

    try:
        update()
    except AgentError:                                          # damaged by a power cut: rebuild it, once
        remove_tree(git_dir)
        update()
    write_json(placed, [a["path"] for a in job["attachments"]])
    for a in job["attachments"]:
        dst = tree / a["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(store.root / "files" / a["sha256"], dst)
    return tree


_PNG_START, _PNG_END = b"\x89PNG\r\n\x1a\n", b"\x00\x00\x00\x00IEND\xaeB`\x82"


def _whole_png(path: Path) -> bool:
    data = path.read_bytes()
    return data.startswith(_PNG_START) and data.endswith(_PNG_END)


def mend(job: dict) -> None:
    """Before resuming: drop what the script and 05k would take as finished but
    a power cut or a stop left half written. Both make them again."""
    run, play = Path(job["run_dir"]), job["play"]
    want = {i["path"]: i["sha256"] for i in job["inputs"] if i["root"] == "data_root"}
    for copy, clip in (("sideline.mp4", play["sideline"]), ("endzone.mp4", play["endzone"])):
        p = run / copy
        if p.is_file() and sha256_file(p) != want.get(f"all22/{play['game']}/{clip}"):
            p.unlink()
    for p in (run / "render_hifi").glob("frame_*.png"):
        if not _whole_png(p):
            p.unlink()


def environment(store: Store, job: dict) -> dict:
    """The PC's own settings and the play's options; nothing inherited stands in for them."""
    s = store.settings
    keep = {k: v for k, v in os.environ.items()
            if k not in PLAY_OPTIONS and k not in REFUSED and not k.startswith(("NFLG_", "GIT_", "PYTHONPATH", "PYTHONHOME"))}
    return {**keep, "NFLG_DATA_ROOT": s["data_root"], "NFLG_THIRD_PARTY": s["third_party"],
            "NFLG_PY_NFLGSPLAT": s["python_nflgsplat"], "NFLG_PY_SMPLX": s["python_smplx"],
            "NFLG_DIAG_DIR": str(store.job_dir(job["id"]) / "diag"), **job["play"]["options"]}


class Worker:
    def __init__(self, store: Store, job: dict):
        self.store, self.job = store, job
        self.dir = store.job_dir(job["id"])
        self.run_dir = Path(job["run_dir"])

    def save(self, **changes) -> None:
        self.job.update(changes)
        self.store.write_job(self.job)

    def announce(self) -> None:
        """Publish where the job is. Trouble is noted, never fatal, and tried again next time."""
        try:
            publish.publish(self.store, self.job)
            self.save(published=self.job["state"] != "running", publish_error=None)
        except Exception as e:
            self.save(publish_error=str(e) or type(e).__name__)

    def _markers(self) -> list[Path]:
        return sorted(self.run_dir.glob(".done_*"), key=lambda p: (p.stat().st_mtime_ns, p.name))

    def look(self) -> None:
        """Note the stages finished so far, and whether to stop."""
        stages = [p.name.removeprefix(".done_") for p in self._markers()]
        if len(stages) > len(self.job["stages"]):
            self.save(stages=stages, stage=stages[-1])
            self.announce()
        if (self.dir / "stop").exists():
            raise Stopped

    def command(self, argv: list[str], cwd: Path, env: dict, name: str) -> str:
        """Run one command into the log, watching for stop. Returns what it printed."""
        log = self.dir / "log.txt"
        begin = log.stat().st_size if log.exists() else 0
        with open(log, "ab") as out:
            proc = launch.child(self.store.root / "agent.pyz", argv, cwd=cwd, env=env, stdout=out,
                                stderr=subprocess.STDOUT)
            try:
                self.save(child=proc.pid)
                while proc.poll() is None:
                    self.look()
                    time.sleep(_POLL)
            finally:
                launch.kill(proc)
        self.look()
        if proc.returncode:
            raise StageFailed(f"{name} exited with code {proc.returncode}", proc.returncode)
        with open(log, "rb") as f:
            f.seek(begin)
            return f.read().decode("utf-8", "replace")

    def pipeline(self, tree: Path, env: dict) -> None:
        play = self.job["play"]
        argv = [self.store.settings["bash"], PIPELINE, self.run_dir.as_posix(), play["sideline"], play["endzone"],
                str(play["los_yards"]), *(["--from-paint"] if play["from_paint"] else [])]
        self.command(argv, tree, env, "the pipeline")
        self.save(exit_code=0)
        if not (self.run_dir / ".done_hifi").exists():
            raise StageFailed("the pipeline ended without its render", 0)

    def measures(self) -> None:
        report = self.dir / "diag" / f"{self.run_dir.name}_latest_plausibility.json"
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):           # 07l never stops a run, so neither does its report
            data = None
        write_json(self.dir / "measures.json", results.public_measures(data))

    def public_render(self, tree: Path, env: dict) -> None:
        """The render that may be published, kept only if nothing shows footage in it."""
        self.save(stage="public_render")
        self.announce()
        python = self.store.settings["python_smplx"]
        env = {**env, "PYTHONPATH": str(tree), "PYTHONIOENCODING": "utf-8"}
        argv = results.render_command(python, self.run_dir, self.job["play"]["options"])
        shutil.rmtree(self.run_dir / "render_public", ignore_errors=True)
        video = self.dir / "public_720.mp4"
        said = self.command(argv, tree, env, "the public render")
        try:
            results.check_render(argv, said)
        except results.Unsafe as e:
            self.save(checks=f"failed: {e}", video="held")
            return
        self.command([python, "-c", results.ENCODE, str(self.run_dir / "render_public" / "play.mp4"), str(video)],
                     tree, env, "the 720p encode")
        self.save(checks="passed", video="made")

    def body(self) -> None:
        tree = checkout(self.store, self.job)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        mend(self.job)
        (self.dir / "diag").mkdir(parents=True, exist_ok=True)
        env = environment(self.store, self.job)
        self.pipeline(tree, env)
        self.measures()
        self.public_render(tree, env)

    def run(self) -> None:
        self.save(worker=os.getpid())
        if self.job["resumes"]:                     # its page may still say "running"
            with contextlib.suppress(Exception):
                publish.publish(self.store, self.store.read_job(self.job["resumes"]))
        self.announce()
        try:
            self.body()
            self.save(state="done", ended=now())
        except Stopped:
            self.save(state="stopped", ended=now())
        except StageFailed as e:
            self.save(state="failed", ended=now(), exit_code=e.code, error=str(e), failed_after=self.job["stage"])
        except Exception as e:
            with open(self.store.root / "agent-errors.log", "a", encoding="utf-8") as f:
                f.write(f"{self.job['id']}\n{traceback.format_exc()}\n")
            self.save(state="failed", ended=now(), error=f"{type(e).__name__}: {e}", failed_after=self.job["stage"])
        self.announce()
        if self.job["shutdown_after"] and self.job["state"] == "done" and self.job["published"]:
            subprocess.run(self.store.settings["shutdown_cmd"], stdin=subprocess.DEVNULL)


def run(store: Store, job_id: str) -> None:
    launch.die_together()
    with store.lock("gpu", wait=10):
        job = store.read_job(job_id)
        if job["state"] == "running":               # else the start gave up on this worker
            Worker(store, job).run()
