"""Publishing a job: three named files, each checked, on its own results branch.

A public push cannot be fully taken back, so everything is checked here, next
to the push, whatever the caller checked before.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import results
from .receive import git, sha256_file
from .results import Unsafe
from .store import AgentError, Store

ALLOWED = ("README.md", "measures.json", "render.mp4")
REF = re.compile(r"refs/heads/results/\d{8}-\d{6}-[0-9a-f]{7}")
MAX = 100 * 1000 * 1000                 # GitHub refuses larger files
_TIMEOUT = 600

_WHO = {f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER")
        for k, v in (("NAME", "nflg-agent"), ("EMAIL", "agent@nflg.invalid"))}


def remote(store: Store) -> tuple[str, dict]:
    """The results repository, and the only identity used to reach it."""
    s = store.settings
    url = s["results_url"]
    if url is None:
        raise AgentError("results_url is not set in pc.json, so nothing was published.")
    if Path(url).is_absolute():                                 # a repository on this machine
        return url, {}
    if not re.fullmatch(r"(ssh://)?git@[A-Za-z0-9.-]+[:/][A-Za-z0-9._/-]+", url):
        raise AgentError(f"results_url = {url!r} must be an SSH address such as git@github.com:OWNER/REPOSITORY.git: "
                         "over https Git would use the owner's own sign-in.")
    key = s["deploy_key"]
    if not key or not Path(key).is_file():
        raise AgentError(f"deploy_key = {key!r} in pc.json is not a file; publishing needs the deploy key.")
    hosts = (store.root / "known_hosts").as_posix()
    return url, {"GIT_SSH_COMMAND": f'ssh -F none -i "{Path(key).as_posix()}" -o IdentitiesOnly=yes -o IdentityAgent=none '
                                    f'-o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=yes '
                                    f'-o UserKnownHostsFile="{hosts}"'}


def _check(store: Store, job: dict, name: str, data: bytes | Path) -> None:
    if name not in ALLOWED:
        raise Unsafe(f"{name!r} may not be published; only {list(ALLOWED)} may.")
    if name == "render.mp4":
        mine = store.job_dir(job["id"]) / "public_720.mp4"
        if not isinstance(data, Path) or data.resolve() != mine.resolve() or data.is_symlink():
            raise Unsafe("render.mp4 may only be this job's own public render.")
        if job.get("checks") != "passed":
            raise Unsafe("render.mp4 may not be published: the render's checks did not pass.")
        with open(data, "rb") as f:
            if f.read(8)[4:] != b"ftyp":
                raise Unsafe("render.mp4 is not an MP4 video.")
        return
    if not isinstance(data, bytes):
        raise Unsafe(f"{name} must be built by the agent.")
    text = data.decode("utf-8")
    try:
        results.check_text(text)
    except Unsafe as e:
        raise Unsafe(f"{name}: {e}") from None
    if name == "measures.json":
        try:
            got = json.loads(text)
        except ValueError:
            raise Unsafe("measures.json is not JSON.") from None
        if got != {"missing": True} and got != results.public_measures(got):
            raise Unsafe("measures.json holds something other than the named measures.")


def push(store: Store, job: dict, files: dict[str, bytes | Path]) -> str:
    """Put exactly these files on the job's branch. Returns the commit."""
    store.job_dir(job["id"])
    ref = f"refs/heads/results/{job['id']}"
    if not REF.fullmatch(ref):
        raise Unsafe(f"{ref!r} is not a results branch.")
    for name, data in files.items():
        _check(store, job, name, data)
    url, env = remote(store)
    repo = store.root / "publish.git"
    repo.mkdir(parents=True, exist_ok=True)
    git(store, repo, "init", "-q", "--bare", env={"GIT_DIR": str(repo)})        # harmless again; mends a half-made one
    blobs = []
    for name, data in sorted(files.items()):
        stdin = data.read_bytes() if isinstance(data, Path) else data
        blob = git(store, repo, "hash-object", "-w", "--stdin", stdin=stdin).stdout.decode().strip()
        blobs.append(f"100644 blob {blob}\t{name}\n")
    tree = git(store, repo, "mktree", stdin="".join(blobs).encode()).stdout.decode().strip()
    net = ("-c", "credential.helper=")                          # never the owner's sign-in
    tip = git(store, repo, *net, "ls-remote", url, ref, env=env, timeout=_TIMEOUT).stdout.decode().split()
    parent = []
    if tip:
        if git(store, repo, "cat-file", "-e", f"{tip[0]}^{{commit}}", check=False).returncode:
            raise AgentError(f"results/{job['id']} was changed by someone else, so it was left alone.")
        if git(store, repo, "rev-parse", f"{tip[0]}^{{tree}}").stdout.decode().strip() == tree:
            return tip[0]
        parent = ["-p", tip[0]]
    commit = git(store, repo, "commit-tree", tree, *parent, "-m", f"{job['play']['name']}: {job['state']}",
                 env=_WHO).stdout.decode().strip()
    git(store, repo, "update-ref", ref, commit)
    git(store, repo, *net, "push", "-q", url, f"{commit}:{ref}", env=env, timeout=_TIMEOUT)
    return commit


def publish(store: Store, job: dict) -> str:
    """Publish the job as it stands: its status, and once done its results."""
    files: dict[str, bytes | Path] = {}
    shown = dict(job)
    if job["state"] == "done":
        folder = store.job_dir(job["id"])
        files["measures.json"] = (folder / "measures.json").read_bytes()
        video = folder / "public_720.mp4"
        if job["video"] == "made" and video.stat().st_size > MAX:
            shown["video"] = "too large, kept on the PC"
        elif job["video"] == "made":
            files["render.mp4"] = video
            shown["video"] = "published"
        shown["hashes"] = {"measures.json": results.sha256(files["measures.json"]),
                           **({"render.mp4": sha256_file(video)} if "render.mp4" in files else {})}
    files["README.md"] = results.status_page(shown).encode()
    with store.lock("publish", wait=_TIMEOUT):
        return push(store, job, files)
