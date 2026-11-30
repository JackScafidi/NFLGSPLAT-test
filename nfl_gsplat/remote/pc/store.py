"""The folder the agent owns on the PC: settings, jobs and locks."""
from __future__ import annotations

import contextlib
import json
import os
import re
import time
import uuid
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl

JOB_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{7}")
_PATHS = ("data_root", "third_party", "python_nflgsplat", "python_smplx", "bash", "git")
_DEFAULTS = {"results_url": None, "deploy_key": None, "min_free_gb": 20,
             "shutdown_cmd": ["shutdown", "/s", "/t", "5"]}


class AgentError(Exception):
    """Something the owner can act on; its message reaches the laptop."""


class Busy(AgentError):
    """Another process holds the lock."""


def _retry(fn):
    """Windows refuses to replace or open a file another process has open for a moment."""
    for attempt in range(40):
        try:
            return fn()
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def write_json(path: Path, data) -> None:
    """Written whole or not at all."""
    text = json.dumps(data, indent=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        _retry(lambda: os.replace(tmp, path))
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path: Path):
    return json.loads(_retry(lambda: path.read_text(encoding="utf-8")))


class Store:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    # --- settings ---

    @property
    def settings(self) -> dict:
        path = self.root / "pc.json"
        if not path.is_file():
            raise AgentError(f"{path} does not exist: run `remote install` on the laptop, then fill it in.")
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            raise AgentError(f"{path} is not valid JSON: {e}") from None
        if not isinstance(data, dict):
            raise AgentError(f"{path} must be one JSON object.")
        unknown = sorted(set(data) - set(_PATHS) - set(_DEFAULTS))
        if unknown:
            raise AgentError(f"{path} has unknown keys {unknown}; the known ones are {[*_PATHS, *_DEFAULTS]}.")
        data = {**_DEFAULTS, **data}
        for k in _PATHS:
            if not isinstance(data.get(k), str) or not Path(data[k]).is_absolute():
                raise AgentError(f"{path}: {k} must be a full path, not {data.get(k)!r}.")
        for k in ("results_url", "deploy_key"):
            if data[k] is not None and not isinstance(data[k], str):
                raise AgentError(f"{path}: {k} must be text or null.")
        if isinstance(data["min_free_gb"], bool) or not isinstance(data["min_free_gb"], (int, float)):
            raise AgentError(f"{path}: min_free_gb must be a number.")
        cmd = data["shutdown_cmd"]
        if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd)):
            raise AgentError(f"{path}: shutdown_cmd must be a list of words.")
        return data

    # --- jobs ---

    def job_dir(self, job: str) -> Path:
        if not isinstance(job, str) or not JOB_ID.fullmatch(job):
            raise AgentError(f"{job!r} is not a job id.")
        return self.root / "jobs" / job

    def read_job(self, job: str) -> dict:
        path = self.job_dir(job) / "job.json"
        if not path.is_file():
            raise AgentError(f"there is no job {job} in {self.root / 'jobs'}.")
        return read_json(path)

    def write_job(self, job: dict) -> None:
        write_json(self.job_dir(job["id"]) / "job.json", job)

    def jobs(self) -> list[dict]:
        """Every job, oldest first."""
        base = self.root / "jobs"
        names = sorted(p.name for p in base.iterdir() if JOB_ID.fullmatch(p.name)) if base.is_dir() else []
        return [read_json(base / n / "job.json") for n in names if (base / n / "job.json").is_file()]

    # --- locks: the system frees one however its process ends ---

    @contextlib.contextmanager
    def lock(self, name: str, wait: float = 2.0):
        """Hold a lock. ``wait`` covers the moment another process spends looking at it."""
        path = self.root / "locks" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        f = open(path, "a+b")
        try:
            end = time.monotonic() + wait
            while True:
                try:
                    f.seek(0)
                    if os.name == "nt":
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= end:
                        raise Busy(f"the {name} lock is held by another process.") from None
                    time.sleep(0.02)
            try:
                yield
            finally:
                f.seek(0)
                if os.name == "nt":
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        finally:
            f.close()

    def is_locked(self, name: str) -> bool:
        try:
            with self.lock(name, wait=0):
                return False
        except Busy:
            return True
