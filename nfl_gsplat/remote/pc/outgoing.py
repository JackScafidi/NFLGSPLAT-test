"""A finished job's own files, for the laptop to copy over SSH."""
from __future__ import annotations

import os
import re
import shutil
import time
import uuid
from pathlib import Path

from .receive import Hashes
from .store import AgentError, Store

_CLIPS = {"sideline.mp4", "endzone.mp4"}            # the script's copies; the laptop has the originals
_OFFER = re.compile(r"outgoing/[0-9a-f]{32}")
_DAY = 24 * 3600


def _files(store: Store, job: dict) -> dict[str, Path]:
    found = {}
    for prefix, base in (("run", Path(job["run_dir"])), ("job", store.job_dir(job["id"]))):
        for p in sorted(base.rglob("*")):
            rel = p.relative_to(base).as_posix()
            if not p.is_file() or p.is_symlink() or p.name.startswith((".", "frame_")) or rel in _CLIPS:
                continue
            found[f"{prefix}/{rel}"] = p
    return found


def _ended(store: Store, job) -> dict:
    j = store.read_job(job)
    if j["state"] == "running" and store.is_locked("gpu"):
        raise AgentError(f"job {job} is running; fetch from the PC when it ends.")
    return j


def manifest(store: Store, job) -> dict:
    j = _ended(store, job)
    hashes = Hashes(store)
    files = [{"path": k, "sha256": hashes(p), "size": p.stat().st_size} for k, p in _files(store, j).items()]
    hashes.save()
    return {"play": j["play"]["name"], "files": files}


def offer(store: Store, job, path) -> dict:
    """Make one file reachable under the agent's own folder."""
    src = _files(store, _ended(store, job)).get(path)
    if src is None:
        raise AgentError(f"{path!r} is not a file of job {job}.")
    folder = store.root / "outgoing"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        if time.time() - old.stat().st_ctime > _DAY:
            old.unlink(missing_ok=True)
    name = uuid.uuid4().hex
    try:
        os.link(src, folder / name)
    except OSError:                                 # another drive
        shutil.copyfile(src, folder / name)
    return {"remote": f"outgoing/{name}"}


def withdraw(store: Store, remote) -> None:
    if not isinstance(remote, str) or not _OFFER.fullmatch(remote):
        raise AgentError(f"{remote!r} is not an offered file.")
    (store.root / remote).unlink(missing_ok=True)
