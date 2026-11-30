"""The agent's commands: ``python agent.pyz <command>`` with JSON on stdin.

The last line of stdout is one JSON object: ``{"ok": true, ...}`` with exit
code 0, or ``{"ok": false, "error": "..."}`` with exit code 1.
"""
from __future__ import annotations

import json
import pkgutil
import shutil
import sys
import traceback
from pathlib import Path

from . import jobs, launch, outgoing, publish as publishing, receive, worker
from .store import AgentError, Store

COMMANDS = {}


def command(fn):
    COMMANDS[fn.__name__] = fn
    return fn


def version() -> str:
    return (pkgutil.get_data(__package__, "VERSION") or b"").decode()


@command
def hello(store: Store, req: dict) -> dict:
    try:
        store.settings  # noqa: B018
        error = None
    except AgentError as e:
        error = str(e)
    return {"version": version(), "root": str(store.root), "settings_error": error,
            "free_gb": round(shutil.disk_usage(store.root).free / 1e9, 1)}


@command
def missing(store: Store, req: dict) -> dict:
    receive.tidy(store)
    snapshot = req.get("snapshot")
    return {"items": receive.missing(store, req["items"]),
            "snapshot": None if snapshot is None else receive.has_snapshot(store, snapshot)}


@command
def accept(store: Store, req: dict) -> dict:
    receive.accept(store, req.get("upload"), req["item"])
    return {}


@command
def accept_bundle(store: Store, req: dict) -> dict:
    receive.accept_bundle(store, req.get("upload"), req.get("sha"), req.get("sha256"))
    return {}


@command
def start(store: Store, req: dict) -> dict:
    return jobs.start(store, req)


@command
def status(store: Store, req: dict) -> dict:
    return jobs.status(store)


@command
def log(store: Store, req: dict) -> dict:
    return jobs.log(store, req.get("job"), req.get("offset", 0))


@command
def stop(store: Store, req: dict) -> dict:
    jobs.stop(store, req.get("job"))
    return {}


@command
def publish(store: Store, req: dict) -> dict:
    jobs.listing(store)                         # a dead job reads interrupted, not running
    job = store.read_job(req.get("job"))
    if job["state"] == "running":
        raise AgentError(f"job {job['id']} is running; it publishes itself.")
    try:
        commit = publishing.publish(store, job)
    except AgentError as e:
        store.write_job({**job, "publish_error": str(e)})
        raise
    store.write_job({**job, "published": True, "publish_error": None})
    return {"commit": commit}


@command
def busy(store: Store, req: dict) -> dict:
    """The running job, if any. Needs no settings, so `install` can ask."""
    return {"job": jobs.running(store)}


@command
def manifest(store: Store, req: dict) -> dict:
    return outgoing.manifest(store, req.get("job"))


@command
def offer(store: Store, req: dict) -> dict:
    return outgoing.offer(store, req.get("job"), req.get("path"))


@command
def withdraw(store: Store, req: dict) -> dict:
    outgoing.withdraw(store, req.get("remote"))
    return {}


@command
def shutdown(store: Store, req: dict) -> dict:
    jobs.shutdown(store, bool(req.get("anyway")))
    return {}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    store = Store(Path(argv[0]).resolve().parent)
    name = argv[1] if len(argv) > 1 else ""
    if name == "guard":                     # not for the laptop: the worker's own processes
        return launch.guard(argv[2:])
    if name == "worker":
        worker.run(store, argv[2])
        return 0
    try:
        if name not in COMMANDS:
            raise AgentError(f"unknown command {name!r}; the commands are {sorted(COMMANDS)}.")
        try:
            req = json.loads(sys.stdin.buffer.read() or b"{}")
        except ValueError:
            req = None
        if not isinstance(req, dict):
            raise AgentError("the request on stdin must be one JSON object.")
        reply = {"ok": True, **COMMANDS[name](store, req)}
    except AgentError as e:
        reply = {"ok": False, "error": str(e)}
    except Exception as e:                  # a bug: say so in one line, keep the details on the PC
        with open(store.root / "agent-errors.log", "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        reply = {"ok": False, "error": f"the agent failed ({type(e).__name__}: {e}); see agent-errors.log on the PC."}
    print(json.dumps(reply))
    return 0 if reply["ok"] else 1
