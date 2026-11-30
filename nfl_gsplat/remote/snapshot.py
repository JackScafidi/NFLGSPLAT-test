"""A snapshot of the owner's code, uncommitted edits included, as a Git commit.

Built in a temporary index, so the owner's index, branch and files are not
touched. Media and large files never enter Git: they are listed as attachments
and sent beside the snapshot. A file that looks like a secret stops the run.
"""
from __future__ import annotations

import fnmatch
import hashlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from nfl_gsplat.errors import SetupError

MEDIA = {".mp4", ".mov", ".png", ".jpg", ".jpeg", ".npz", ".gif"}
MAX_BYTES = 5 * 1024 * 1024
SECRETS = (".env*", "kaggle.json", "local.yaml", "remote.yaml", "*.pem", "id_*")
_SOURCE = {".py", ".md", ".sh", ".yaml", ".yml", ".toml"}     # id_*.py is code, not a key

_IDENTITY = {"GIT_AUTHOR_NAME": "nflg-snapshot", "GIT_AUTHOR_EMAIL": "snapshot@nflg.invalid",
             "GIT_COMMITTER_NAME": "nflg-snapshot", "GIT_COMMITTER_EMAIL": "snapshot@nflg.invalid"}


@dataclass(frozen=True)
class Attachment:
    path: str
    sha256: str
    size: int


@dataclass(frozen=True)
class Snapshot:
    sha: str
    base: str
    changed: tuple[str, ...]
    attachments: tuple[Attachment, ...]


def _git(repo: Path, *args: str, env: dict | None = None, stdin: bytes | None = None) -> bytes:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    r = subprocess.run(["git", "--literal-pathspecs", *args], cwd=repo, env={**clean, **(env or {})},
                       input=stdin, capture_output=True)
    if r.returncode:
        raise SetupError(f"git {args[0]} failed in {repo}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def _names(out: bytes) -> list[str]:
    return [n.decode() for n in out.split(b"\0") if n]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _looks_secret(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    if any(fnmatch.fnmatchcase(name, pat) for pat in SECRETS if pat != "id_*"):
        return True
    return name.startswith("id_") and Path(name).suffix not in _SOURCE


def _stays_out(repo: Path, path: str) -> bool:
    """Media or large: sent beside the snapshot, never put in Git."""
    f = repo / path
    return Path(path).suffix.lower() in MEDIA or (f.is_file() and f.stat().st_size > MAX_BYTES)


def make(repo: Path) -> Snapshot:
    repo = Path(os.fsdecode(_git(Path(repo), "rev-parse", "--show-toplevel")).strip())
    base = _git(repo, "rev-parse", "HEAD").decode().strip()
    if _git(repo, "ls-files", "-u"):
        raise SetupError(f"{repo} has a merge conflict: finish or abort the merge, then run again.")
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        owners = Path(os.fsdecode(_git(repo, "rev-parse", "--path-format=absolute", "--git-path", "index")).strip())
        shutil.copy2(owners, index)      # a copy knows staged files; keeping its time keeps Git's racy-edit check
        env = {"GIT_INDEX_FILE": str(index)}
        seen = _names(_git(repo, "ls-files", "-z", "-m", "-o", "--exclude-standard", env=env))
        nested = [p for p in seen if p.endswith("/")]
        if nested:
            raise SetupError(f"{nested} hold their own Git repositories: ignore them or move them out of {repo}.")
        paths = sorted(set(seen))
        staged = _names(_git(repo, "diff-index", "--cached", "--name-only", "--no-renames", "-z", "HEAD", env=env))
        present = [p for p in {*paths, *staged} if os.path.lexists(repo / p)]
        secrets = sorted(p for p in present if _looks_secret(p))
        if secrets:
            raise SetupError(f"these look like secrets, so nothing was sent: {secrets}. Move them out of {repo}, "
                             "or add them to .gitignore.")
        out = {p for p in present if _stays_out(repo, p)}
        code = [p for p in paths if p not in out]
        add = [p for p in code if os.path.lexists(repo / p)]
        gone = [p for p in code if not os.path.lexists(repo / p)]
        if add:
            _git(repo, "update-index", "--add", "-z", "--stdin", env=env, stdin="\0".join(add).encode() + b"\0")
        if gone:
            _git(repo, "update-index", "--force-remove", "-z", "--stdin", env=env,
                 stdin="\0".join(gone).encode() + b"\0")
        for p in sorted(out):                                # back to HEAD's version, or out if HEAD has none
            entry = _git(repo, "ls-tree", "-z", "HEAD", "--", p).split(b"\0")[0].decode()
            if entry:
                mode, _kind, blob = entry.split("\t")[0].split()
                _git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{p}", env=env)
            else:
                _git(repo, "update-index", "--force-remove", "--", p, env=env)
        tree = _git(repo, "write-tree", env=env).decode().strip()
    when = _git(repo, "show", "-s", "--format=%cI", "HEAD").decode().strip()
    sha = _git(repo, "commit-tree", tree, "-p", base, "-m", "snapshot",
               env={**_IDENTITY, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}).decode().strip()
    _git(repo, "update-ref", f"refs/snapshots/{sha}", sha)
    changed = _names(_git(repo, "diff-tree", "-r", "--name-only", "--no-renames", "-z", base, sha))
    return Snapshot(sha=sha, base=base, changed=tuple(sorted(changed)),
                    attachments=tuple(Attachment(p, sha256_file(repo / p), (repo / p).stat().st_size)
                                      for p in sorted(out)))


def bundle(repo: Path, snap: Snapshot, out: Path) -> None:
    """The snapshot and its history as one file (about 4 MB)."""
    _git(Path(repo), "bundle", "create", "-q", str(Path(out).resolve()), f"refs/snapshots/{snap.sha}")


def patch(repo: Path, snap: Snapshot) -> str:
    """The uncommitted edits, as a diff against the commit they were made on."""
    return _git(Path(repo), "diff", "--no-color", "--no-ext-diff", snap.base, snap.sha).decode("utf-8", "replace")
