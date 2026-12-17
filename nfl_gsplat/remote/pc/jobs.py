"""Starting, listing, following and stopping jobs."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import launch, receive
from .store import AgentError, Busy, Store

PLAY_OPTIONS = frozenset(
    "RED WHITE OFFENCE SEASON WEEK GRID_PX KICKING ENDZONE_WEIGHT ONE_VIEW CUT_TO_FRAME "
    "PAIR_ADDITIONS_ONLY FUSE REFIT_EZ RENDER_ABS GAIT LIVE_LO END_LIVE SMOOTH_CAMERAS JOINT_CAMERAS".split())   # scripts/pipeline_play.sh

# What the script takes but a remote run cannot, and why.
REFUSED = {
    "from_paint": "from_paint: false needs the play-dir's recon.npz from an earlier solve, and every remote job has a new play-dir.",
    "SEED_FROM": "SEED_FROM is not supported in remote runs: the folder it names is not one of the run's recorded inputs.",
}

_FOLDER = re.compile(r"[A-Za-z0-9_-]+")
_START_SECONDS = 30
_LOG_CHUNK = 64 * 1024


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def free_gb(store: Store) -> float:
    base = Path(store.settings["data_root"])
    base.mkdir(parents=True, exist_ok=True)
    return round(shutil.disk_usage(base).free / 1e9, 1)


# --- reading ---

def _refresh(store: Store) -> list[dict]:
    """Jobs as they are. The lock is looked at first: a worker writes its last
    state before it lets go, so one still 'running' after that is dead."""
    live = store.is_locked("gpu")
    jobs = store.jobs()
    for j in jobs:
        if j["state"] == "running" and not live:
            j.update(state="interrupted", ended=now())
            store.write_job(j)
    return jobs


def listing(store: Store) -> list[dict]:
    """Every job, newest first."""
    try:
        with store.lock("start", wait=0):
            jobs = _refresh(store)
    except Busy:                                # a start is in progress: its worker may not hold the lock yet
        jobs = store.jobs()
    return jobs[::-1]


def running(store: Store) -> str | None:
    return next((j["id"] for j in listing(store) if j["state"] == "running"), None)


def shutdown(store: Store, anyway: bool) -> None:
    """Shut Windows down, with no job running or starting and nothing left to publish."""
    with store.lock("start", wait=_START_SECONDS + 15):
        jobs = _refresh(store)
        if store.is_locked("gpu"):
            raise AgentError(f"job {next((j['id'] for j in jobs if j['state'] == 'running'), 'unknown')} is running; "
                             "the PC stays on.")
        waiting = [j["id"] for j in jobs if j["state"] == "done" and not j["published"]]
        if waiting and store.settings["results_url"] and not anyway:
            raise AgentError(f"results of {waiting} are not published; the PC stays on. Run `remote publish <job>`, "
                             "or `remote down --anyway` (they stay on the PC).")
        subprocess.run(store.settings["shutdown_cmd"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def status(store: Store) -> dict:
    keep = ("id", "state", "stage", "stages", "started", "ended", "snapshot", "failed_after", "published",
            "publish_error", "error")
    return {"free_gb": free_gb(store),
            "jobs": [{**{k: j.get(k) for k in keep}, "play": j["play"]["name"]} for j in listing(store)]}


def log(store: Store, job, offset) -> dict:
    path = store.job_dir(job) / "log.txt"
    store.read_job(job)
    if not isinstance(offset, int) or offset < 0:
        raise AgentError("offset must be a position in the log.")
    if not path.is_file():
        return {"text": "", "offset": offset}
    with open(path, "rb") as f:
        f.seek(offset)
        data = f.read(_LOG_CHUNK)
    return {"text": data.decode("utf-8", "replace"), "offset": offset + len(data)}


# --- starting ---

def _check_play(play: dict) -> None:
    for key in ("name", "game", "play"):
        if not isinstance(play.get(key), str) or not _FOLDER.fullmatch(play[key]):
            raise AgentError(f"the play's {key} is not a plain name: {play.get(key)!r}.")
    for key in ("sideline", "endzone"):
        if "/" in receive.plain(play.get(key)):
            raise AgentError(f"the play's {key} is not a plain name: {play[key]!r}.")
    options = play.get("options") or {}
    if play.get("from_paint") is not True:
        raise AgentError(REFUSED["from_paint"])
    if "SEED_FROM" in options:
        raise AgentError(REFUSED["SEED_FROM"])
    unknown = sorted(set(options) - PLAY_OPTIONS)
    if unknown:
        raise AgentError(f"unknown play options {unknown}.")
    bad = sorted(k for k, v in options.items() if not isinstance(v, str))
    if bad:
        raise AgentError(f"play options {bad} must be text.")


def _check_machine(store: Store) -> None:
    s = store.settings
    for key in ("bash", "git", "python_nflgsplat", "python_smplx"):
        if not Path(s[key]).is_file():
            raise AgentError(f"pc.json: {key} = {s[key]} does not exist.")
    free = free_gb(store)
    if free < s["min_free_gb"]:
        raise AgentError(f"only {free} GB free on the PC; a run needs {s['min_free_gb']} GB (min_free_gb in pc.json).")


def _run_dir(store: Store, req: dict, jobs: list[dict]) -> tuple[Path, str, dict | None]:
    """The run's folder, its key, and the job it resumes."""
    play = req["play"]
    inputs = sorted((i["root"], i["path"], i["sha256"]) for i in req["inputs"])
    described = json.dumps([req["snapshot"], play, inputs], sort_keys=True)
    key = hashlib.sha256(described.encode()).hexdigest()
    base = (Path(store.settings["data_root"]) / "all22" / play["game"]
            / f"{play['play']}__{req['snapshot'][:7]}-{key[:4]}")
    last = next((j for j in reversed(jobs) if j.get("run_key") == key), None)
    if last is not None and not req["again"]:
        if last["state"] == "done":
            raise AgentError(f"this code and these inputs already ran (job {last['id']}); use --again to run them "
                             "again in a new folder.")
        return Path(last["run_dir"]), key, last
    folder, n = base, 1
    while folder.exists():
        n += 1
        folder = base.with_name(f"{base.name}-{n}")
    return folder, key, None


def _new_id(store: Store, snapshot: str) -> str:
    while True:
        job = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{snapshot[:7]}"
        if not store.job_dir(job).exists():
            return job
        time.sleep(0.2)


def start(store: Store, req: dict) -> dict:
    """Start the job, and return only once its worker is running on its own."""
    with store.lock("start", wait=_START_SECONDS + 15):
        jobs = _refresh(store)
        if store.is_locked("gpu"):
            running = next((j["id"] for j in reversed(jobs) if j["state"] == "running"), "unknown")
            raise AgentError(f"job {running} is running; one job runs at a time.")
        _check_play(req["play"])
        _check_machine(store)
        if not receive.has_snapshot(store, req["snapshot"]):
            raise AgentError(f"snapshot {req['snapshot']} is not on the PC; run again.")
        absent = [i["path"] for i in receive.missing(store, req["inputs"])]
        if absent:
            raise AgentError(f"these inputs are not on the PC as the laptop has them: {absent}; run again.")
        for a in req["attachments"]:                          # the path has no way out, the digest is one
            receive.destination(store, {"root": "files", "path": a["path"], "sha256": a.get("sha256")})
        receive.set_aside(store, req["listing"], req["inputs"])
        folder, key, resumed = _run_dir(store, req, jobs)
        job = {"id": _new_id(store, req["snapshot"]), "state": "running", "stage": None, "stages": [],
               "play": req["play"], "snapshot": req["snapshot"], "base": req["base"], "changed": req["changed"],
               "inputs": req["inputs"], "attachments": req["attachments"], "run_dir": str(folder), "run_key": key,
               "resumes": resumed["id"] if resumed else None, "shutdown_after": bool(req["shutdown_after"]),
               "started": now(), "ended": None, "exit_code": None, "error": None, "failed_after": None,
               "worker": None, "child": None, "published": False, "publish_error": None,
               "checks": None, "video": None, "hashes": {}}
        store.write_job(job)
        (store.job_dir(job["id"]) / "changes.patch").write_text(req["patch"], encoding="utf-8", newline="")
        launch.start([launch.PYTHON, str(store.root / "agent.pyz"), "worker", job["id"]], store.root)
        end = time.monotonic() + _START_SECONDS
        while time.monotonic() < end:
            if store.read_job(job["id"])["worker"]:
                return {"job": job["id"], "resumed": resumed is not None}
            time.sleep(0.1)
        job.update(state="failed", ended=now(), error="the worker did not start")
        store.write_job(job)
        raise AgentError(f"job {job['id']} did not start within {_START_SECONDS} seconds; see agent-errors.log on the PC.")


def stop(store: Store, job) -> None:
    state = store.read_job(job)["state"]
    if state != "running" or not store.is_locked("gpu"):
        raise AgentError(f"job {job} is not running.")
    (store.job_dir(job) / "stop").touch()
