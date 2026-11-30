"""Files arriving on the PC: checked by hash before they take their real name."""
from __future__ import annotations

import errno
import hashlib
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from .store import AgentError, Store, _retry, read_json, write_json

ROOTS = ("data_root", "third_party", "checkout", "files")
_HASH = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_UPLOAD = re.compile(r"incoming/[A-Za-z0-9._-]+")
_DAY = 24 * 3600
_NAMES = {"ls-remote", "push", "fetch"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


class Hashes:
    """SHA-256 by path, remembered on (size, mtime)."""

    def __init__(self, store: Store):
        self.file = store.root / "hash-cache.json"
        try:
            self.known = read_json(self.file)
        except (OSError, ValueError):
            self.known = {}

    def __call__(self, path: Path) -> str:
        st = path.stat()
        stamp = [st.st_size, st.st_mtime_ns]
        hit = self.known.get(str(path))
        if hit and hit[:2] == stamp:
            return hit[2]
        digest = sha256_file(path)
        self.known[str(path)] = [*stamp, digest]
        return digest

    def save(self) -> None:
        write_json(self.file, self.known)


def plain(path) -> str:
    """A relative path with no way out of its folder."""
    parts = path.split("/") if isinstance(path, str) else [""]
    if any(p in ("", ".", "..") for p in parts) or any(c in path for c in '\\:*?"<>|\0'):
        raise AgentError(f"{path!r} is not a plain path inside its folder.")
    return path


def destination(store: Store, item: dict) -> Path:
    root, path, digest = item.get("root"), plain(item.get("path")), item.get("sha256")
    if root not in ROOTS:
        raise AgentError(f"{root!r} is not a place files are sent to; those are {list(ROOTS)}.")
    if not isinstance(digest, str) or not _HASH.fullmatch(digest):
        raise AgentError(f"{path}: {digest!r} is not a SHA-256.")
    if root == "files":
        return store.root / "files" / digest
    return (store.root / "checkout" if root == "checkout" else Path(store.settings[root])) / path


def missing(store: Store, items: list[dict]) -> list[dict]:
    """The items the PC does not have, byte for byte."""
    where = [(i, destination(store, i)) for i in items]
    hashes = Hashes(store)
    need = [i for i, p in where
            if not p.is_file() or p.stat().st_size != i["size"] or hashes(p) != i["sha256"]]
    hashes.save()
    return need


def has_snapshot(store: Store, sha) -> bool:
    if not isinstance(sha, str) or not _COMMIT.fullmatch(sha):
        raise AgentError(f"{sha!r} is not a snapshot's full hash.")
    repo = store.root / "code.git"
    if not repo.is_dir():
        return False
    env = {"GIT_DIR": str(repo)}                                # never a repository above it
    ref = f"refs/snapshots/{sha}"
    found = git(store, repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", check=False, env=env)
    return (found.stdout.decode().strip() == sha                # and whole: a power cut can leave empty objects
            and git(store, repo, "fsck", "--no-dangling", "--no-progress", ref, check=False, env=env).returncode == 0)


def remove_tree(path: Path) -> None:
    """Git's object files are read-only, which Windows will not delete."""
    def writable(fn, p, _):
        os.chmod(p, 0o700)
        fn(p)

    if path.exists():
        shutil.rmtree(path, onerror=writable)


def git(store: Store, cwd: Path, *args: str, check: bool = True, env: dict | None = None,
        stdin: bytes | None = None, timeout: float | None = None) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    name = next((a for a in args if a in _NAMES), args[0])
    try:
        r = subprocess.run([store.settings["git"], *args], cwd=cwd, input=b"" if stdin is None else stdin,
                           capture_output=True, timeout=timeout,
                           env={**clean, "GIT_TERMINAL_PROMPT": "0", **(env or {})})
    except subprocess.TimeoutExpired:
        raise AgentError(f"git {name} gave no answer in {timeout:.0f} seconds.") from None
    if check and r.returncode:
        raise AgentError(f"git {name} failed: {r.stderr.decode(errors='replace').strip()}")
    return r


def _take(store: Store, upload, digest: str, what: str) -> Path:
    if not isinstance(upload, str) or not _UPLOAD.fullmatch(upload):
        raise AgentError(f"{upload!r} is not an upload.")
    part = store.root / upload
    if not part.is_file():
        raise AgentError(f"the upload of {what} did not arrive; run again.")
    with open(part, "rb+") as f:
        os.fsync(f.fileno())                                    # on the disk before its hash is remembered
    if sha256_file(part) != digest:
        part.unlink()
        raise AgentError(f"the upload of {what} does not match its hash (cut short, or the file changed while "
                         "it was sent); run again.")
    return part


def place(src: Path, dst: Path) -> None:
    """Move, whole or not at all, across drives too."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        _retry(lambda: os.replace(src, dst))
    except OSError as e:
        if e.errno != errno.EXDEV and getattr(e, "winerror", None) != 17:       # 17: another drive
            raise
        tmp = dst.with_name(f".{uuid.uuid4().hex}.part")
        try:
            shutil.copy2(src, tmp)
            _retry(lambda: os.replace(tmp, dst))
        finally:
            tmp.unlink(missing_ok=True)
        src.unlink()


def accept(store: Store, upload, item: dict) -> None:
    dst = destination(store, item)
    part = _take(store, upload, item["sha256"], item["path"])
    try:
        if item["root"] != "files" and store.is_locked("gpu"):
            raise AgentError(f"a job is running, so its inputs are not replaced ({item['path']}); wait for it, "
                             "or `remote stop`.")
        if dst.is_file() and item["root"] != "files":
            old = sha256_file(dst)
            if old != item["sha256"]:
                place(dst, store.root / "replaced" / old / dst.name)
        place(part, dst)
    finally:
        part.unlink(missing_ok=True)


def accept_bundle(store: Store, upload, sha, digest) -> None:
    has_snapshot(store, sha)
    part = _take(store, upload, digest, f"snapshot {sha}")
    try:
        repo, ref = store.root / "code.git", f"refs/snapshots/{sha}"
        for attempt in range(2):
            if attempt:                                         # damaged: the bundle holds the whole history
                remove_tree(repo)
            repo.mkdir(parents=True, exist_ok=True)
            env = {"GIT_DIR": str(repo)}
            git(store, repo, "init", "-q", "--bare", check=False, env=env)
            git(store, repo, "fetch", "-q", "--no-tags", str(part), f"+{ref}:{ref}", check=False, env=env)
            if has_snapshot(store, sha):
                return
        raise AgentError(f"the upload does not hold snapshot {sha}; run again.")
    finally:
        part.unlink(missing_ok=True)


def set_aside(store: Store, listing: list[dict], items: list[dict]) -> None:
    """Inputs the laptop no longer has must not be read: they are moved, not deleted."""
    keep = {(i["root"], i["path"]) for i in items}
    for row in listing:
        root, pattern = row.get("root"), row.get("glob")
        plain(pattern.replace("*", "x") if isinstance(pattern, str) else None)
        if root not in ("data_root", "third_party"):            # the checkout's weights also download themselves
            continue
        base = Path(store.settings[root])
        for f in sorted(base.glob(pattern)):
            parts = f.relative_to(base).parts
            if f.is_file() and not {".git", "__pycache__", ".gitkeep"} & set(parts) and (root, "/".join(parts)) not in keep:
                place(f, store.root / "replaced" / sha256_file(f) / f.name)


def tidy(store: Store) -> None:
    """Uploads nobody finished, a day later."""
    folder = store.root / "incoming"
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.iterdir():
        if f.is_file() and time.time() - f.stat().st_mtime > _DAY:
            f.unlink(missing_ok=True)
