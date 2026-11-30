"""Run plays on the PC from the laptop: ``python -m nfl_gsplat.remote <command>``.

See docs/Reference/remote-runs.md.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from time import sleep

from nfl_gsplat import settings as st
from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import gate as gt
from nfl_gsplat.remote import gate_all
from nfl_gsplat.remote import inputs as inp
from nfl_gsplat.remote import snapshot as sn
from nfl_gsplat.remote import transport as tr
from nfl_gsplat.remote.config import PLAYS, RemoteConfig, load_play, load_remote
from nfl_gsplat.remote.github import Results
from nfl_gsplat.remote.pc.receive import plain
from nfl_gsplat.remote.pc.store import AgentError
from nfl_gsplat.remote.snapshot import sha256_file

_UP_SECONDS, _DOWN_SECONDS, _STEP = 300, 180, 5

# pc.json as `install` first writes it: the owner checks every path.
_PC_JSON = {"python_nflgsplat": "C:/path/to/python.exe", "python_smplx": "C:/path/to/python.exe",
            "bash": "C:/Program Files/Git/bin/bash.exe", "git": "C:/Program Files/Git/cmd/git.exe",
            "results_url": None, "deploy_key": None, "min_free_gb": 20, "shutdown_cmd": ["shutdown", "/s", "/t", "5"]}


@dataclass
class Context:
    config: RemoteConfig
    transport: tr.Transport
    settings: st.Settings
    repo: Path = st.REPO_ROOT
    plays: Path = PLAYS
    listing: Path = inp.LISTING


def _context() -> Context:
    cfg = load_remote()
    return Context(cfg, tr.SshTransport(cfg), st.get())


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _jobs(c: Context) -> list[dict]:
    """The PC's jobs, newest first."""
    return c.transport.call("status")["jobs"]


def _pick(c: Context, job: str | None) -> str:
    if job:
        return job
    jobs = _jobs(c)
    if not jobs:
        raise SetupError("no job has run on the PC yet.")
    return jobs[0]["id"]


# --- the commands ---

def install(c: Context, a) -> int:
    c.transport.prepare()
    try:
        running = c.transport.call("busy")["job"]
    except tr.Unreachable:
        raise
    except SetupError:                          # no agent yet, or one too old to ask
        running = None
    if running:
        raise SetupError(f"job {running} is running; install when it ends.")
    with tempfile.TemporaryDirectory() as tmp:
        agent = Path(tmp) / "agent.pyz"
        tr.build_agent(agent)
        c.transport.put(agent, "agent.pyz")
        hello = tr.require_agent(c.transport)
        print(f"Agent installed in {hello['root']} on the PC.")
        if "does not exist" in (hello["settings_error"] or ""):
            template = Path(tmp) / "pc.json"
            root = c.config.pc_root
            template.write_text(json.dumps({"data_root": f"{root}/data", "third_party": f"{root}/third_party",
                                            **_PC_JSON}, indent=1), encoding="utf-8")
            c.transport.put(template, "pc.json")
            print(f"Wrote {root}/pc.json on the PC: check every path in it before the first run.")
        elif hello["settings_error"]:
            print(f"Fix before the first run: {hello['settings_error']}")
    return 0


def up(c: Context, a) -> int:
    for _ in range(_UP_SECONDS // _STEP):
        try:
            hello = c.transport.call("hello")
        except tr.Unreachable:
            sleep(_STEP)
            continue
        print(f"The PC answers ({hello['free_gb']} GB free).")
        return 0
    raise SetupError(f"the PC did not answer in {_UP_SECONDS // 60} minutes. Check that the plug is on in the Alexa app "
                     "(if it already was, and the PC is off, switch it off for 10 seconds and on again), the BIOS option "
                     "Restore on AC/Power Loss, and Tailscale on both machines.")


def down(c: Context, a) -> int:
    tr.require_agent(c.transport)
    c.transport.call("shutdown", {"anyway": a.anyway})
    for _ in range(_DOWN_SECONDS // _STEP):
        sleep(_STEP)
        try:
            c.transport.call("hello")
        except tr.Unreachable:
            print("The PC has stopped answering. Give Windows another minute, then switch the plug off.")
            return 0
    raise SetupError("the PC still answers: Windows has not shut down. Leave the plug on, and look at the PC.")


def run(c: Context, a) -> int:
    play = load_play(a.play, c.plays)
    tr.require_agent(c.transport)
    running = c.transport.call("busy")["job"]
    if running:
        raise SetupError(f"job {running} is running; one job runs at a time. `remote stop` stops it.")
    snap = sn.make(c.repo)
    print(f"Code:      snapshot {snap.sha[:7]} ({snap.base[:7]} + {_count(len(snap.changed), 'edited file')})")
    items = inp.collect(play, snap, c.settings, c.repo, listing=c.listing)
    inp.send_bundle(c.transport, c.repo, snap)
    sent = inp.send(c.transport, items, lambda i: inp.local_path(i, c.settings, c.repo),
                    lambda i: print(f"Sending:   {i.path} ({i.size / 1e6:.1f} MB)", flush=True))
    print(f"Inputs:    {_count(sent, 'file')} sent, {len(items)} confirmed on the PC by hash")
    r = c.transport.call("start", {
        "play": play.as_dict(), "snapshot": snap.sha, "base": snap.base, "changed": list(snap.changed),
        "inputs": [asdict(i) for i in items], "attachments": [asdict(x) for x in snap.attachments],
        "listing": inp.globs(c.listing), "patch": sn.patch(c.repo, snap), "again": a.again, "shutdown_after": a.shutdown_after})
    print(f"Job:       {r['job']} is running on the PC{' (resumed)' if r['resumed'] else ''}")
    print("The laptop can disconnect now. `remote status` shows where it is.")
    return 0


def _row(j: dict) -> str:
    note = j.get("error") or j.get("publish_error") or ""
    stage = f"after {j['failed_after']}" if j.get("failed_after") else j.get("stage") or ""
    out = "" if j["state"] in ("running", "interrupted") else "published" if j.get("published") else "not published"
    return f"{j['id']}  {j['state']:<12} {stage:<16} {j['play']}  {out}{'  ' + note if note else ''}".rstrip()


def status(c: Context, a) -> int:
    try:
        tr.require_agent(c.transport)
        r = c.transport.call("status")
    except tr.Unreachable:
        g = Results(c.config.results_url, c.config.results_dir)
        print("The PC does not answer; this is what it last put on GitHub.")
        for job in g.jobs()[::-1][:10]:
            s = g.status(job)
            print(f"{job}  {s.get('state', '?'):<12} {s.get('stage', ''):<16} {s.get('play', '')}")
        return 0
    print(f"The PC answers: {r['free_gb']} GB free.")
    for j in r["jobs"][:10]:
        print(_row(j))
    return 0


def logs(c: Context, a) -> int:
    tr.require_agent(c.transport)
    job, offset = _pick(c, a.job), 0
    try:
        while True:
            state = next((j["state"] for j in _jobs(c) if j["id"] == job), None)
            while (r := c.transport.call("log", {"job": job, "offset": offset}))["text"]:
                print(r["text"], end="", flush=True)
                offset = r["offset"]
            if not a.follow or state != "running":
                return 0
            sleep(2)
    except KeyboardInterrupt:
        print(f"\nStopped following. Job {job} is still running on the PC.")
        return 0


def _from_pc(c: Context, job: str | None) -> tuple[Path, int]:
    tr.require_agent(c.transport)
    job = _pick(c, job)
    r = c.transport.call("manifest", {"job": job})
    folder = c.config.results_dir / f"{r['play']}__{job}" / "pc"
    copied = 0
    for f in r["files"]:
        dst = folder / plain(f["path"])
        if dst.is_file() and dst.stat().st_size == f["size"] and sha256_file(dst) == f["sha256"]:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        part = dst.with_name(dst.name + ".part")
        remote = c.transport.call("offer", {"job": job, "path": f["path"]})["remote"]
        try:
            c.transport.get(remote, part)
            if sha256_file(part) != f["sha256"]:
                raise SetupError(f"{f['path']} arrived with a different hash, so it was not kept; fetch again.")
            os.replace(part, dst)
        finally:
            part.unlink(missing_ok=True)
            c.transport.call("withdraw", {"remote": remote})
        copied += 1
    return folder, copied


def fetch(c: Context, a) -> int:
    if a.from_pc:
        folder, n = _from_pc(c, a.job)
        print(f"{_count(n, 'file')} copied from the PC to {folder}")
    else:
        folder, names = Results(c.config.results_url, c.config.results_dir).fetch(a.job, c.config.results_dir)
        print(f"{', '.join(names)} copied from GitHub to {folder}")
    return 0


def publish(c: Context, a) -> int:
    tr.require_agent(c.transport)
    job = _pick(c, a.job)
    c.transport.call("publish", {"job": job})
    print(f"Job {job} is published on results/{job}.")
    return 0


def stop(c: Context, a) -> int:
    tr.require_agent(c.transport)
    job = c.transport.call("busy")["job"]
    if not job:
        raise SetupError("no job is running.")
    c.transport.call("stop", {"job": job})
    print(f"Job {job} is stopping. The same run can resume it later.")
    return 0


def _result(c: Context, job: str, folder: Path):
    """What a finished stand-in job left, or None."""
    files = {f["path"]: f for f in c.transport.call("manifest", {"job": job})["files"]}
    if "run/result.json" not in files:
        return None
    remote, local = c.transport.call("offer", {"job": job, "path": "run/result.json"})["remote"], folder / job
    try:
        c.transport.get(remote, local)
    finally:
        c.transport.call("withdraw", {"remote": remote})
    if sha256_file(local) != files["run/result.json"]["sha256"]:
        raise SetupError(f"the result of {job} arrived with a different hash; check again.")
    return json.loads(local.read_text(encoding="utf-8")).get("value")


def _gate_run(c: Context, kind: str, case: str, resume: bool = False) -> int:
    with gt.project(kind, case) as p:
        own = replace(c, settings=p.settings, repo=p.repo, plays=p.plays, listing=p.listing)
        return run(own, argparse.Namespace(play=p.play, again=not resume, shutdown_after=False))


def _gate_rows(c: Context) -> tuple[list[gt.Row], bool]:
    tr.require_agent(c.transport)
    jobs = [j for j in _jobs(c) if j["play"].startswith("gate-")]
    with tempfile.TemporaryDirectory() as tmp:
        values: dict = {}

        def value(j: dict):
            if j["id"] not in values:
                values[j["id"]] = _result(c, j["id"], Path(tmp))
            return values[j["id"]]

        return gt.judge(jobs, value)


def gate(c: Context, a) -> int:
    if a.what == "run":
        code = _gate_run(c, a.kind, a.case, a.resume)
        print(f"\nNow:       {gt.CASES[a.case]}")
        return code
    if a.what == "run-all":
        steps = gate_all.Steps(c.transport.call, lambda k, n: _gate_run(c, k, n),
                               lambda job: logs(c, argparse.Namespace(job=job, follow=True)), lambda: _gate_rows(c)[0])
        with gate_all.Laptop(a.wifi) as laptop:
            gate_all.run_all(steps, laptop, c.config.results_dir / "gate.json")
        print()
    rows, passed = _gate_rows(c)
    for r in rows:
        print(f"{r.kind:<5} {r.case:<15} {r.verdict:<32} {r.job}".rstrip())
    if a.what == "run-all":
        print("\nEvery unattended case passed. Left to run by hand, if not yet: "
              + ", ".join(f"{k} {n}" for k, n in gate_all.BY_HAND) + ".")
    print("\nThe disconnect gate has passed." if passed else "\nThe disconnect gate has NOT passed yet.")
    return 0 if passed or a.what == "run-all" else 1


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="remote", description="Run plays on the PC from the laptop.")
    sub = ap.add_subparsers(dest="command", required=True)

    def add(fn: Callable, text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(fn.__name__, help=text, description=text)
        p.set_defaults(fn=fn)
        return p

    add(install, "put this code's agent on the PC")
    add(up, "wait for the PC after switching the plug on")
    p = add(down, "shut Windows down on the PC")
    p.add_argument("--anyway", action="store_true", help="even if a result is not published yet (it stays on the PC)")
    p = add(run, "send this code and a play's inputs, and start the job")
    p.add_argument("play", help="a file in configs/plays, without .yaml")
    p.add_argument("--again", action="store_true", help="run finished code again, in a new folder")
    p.add_argument("--shutdown-after", action="store_true", help="shut the PC down once the results are published")
    add(status, "what is running, from the PC or else GitHub")
    p = add(logs, "a job's log (the newest job by default)")
    p.add_argument("job", nargs="?")
    p.add_argument("-f", "--follow", action="store_true", help="keep printing until the job ends (Ctrl-C leaves it running)")
    p = add(fetch, "copy a job's results to the laptop (the newest job by default)")
    p.add_argument("job", nargs="?")
    p.add_argument("--from-pc", action="store_true", help="everything that is not public, straight from the PC")
    p = add(publish, "publish a finished job's results again")
    p.add_argument("job", nargs="?")
    add(stop, "stop the running job")
    p = add(gate, "the disconnect tests, with a stand-in job and no footage")
    what = p.add_subparsers(dest="what", required=True)
    q = what.add_parser("run", help="start one case")
    q.add_argument("kind", choices=gt.KINDS)
    q.add_argument("case", choices=list(gt.CASES))
    q.add_argument("--resume", action="store_true", help="continue the case's interrupted run")
    q = what.add_parser("run-all", help="run every case but the shutdowns, one after another, unattended")
    q.add_argument("--wifi", metavar="NAME", help="the laptop's saved Wi-Fi network, if it cannot be found")
    what.add_parser("check", help="judge every case run so far")
    return ap


def main(argv: list[str] | None = None, ctx: Context | None = None) -> int:
    a = _parser().parse_args(argv)
    try:
        return a.fn(ctx or _context(), a)
    except tr.Unreachable as e:
        msg = f"{e} Switch the plug on and run `remote up`."
    except (SetupError, AgentError) as e:
        msg = str(e)
    except FileNotFoundError as e:              # ssh, scp or git is not installed
        msg = f"{e.filename or e} was not found; install it and try again."
    print("remote: " + " ".join(msg.split()), file=sys.stderr)
    return 1
