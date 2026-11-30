"""What a run reads that Git does not carry, and getting it onto the PC.

The laptop holds the master copy. Files are compared by SHA-256, sent under a
temporary name, checked by the agent, and only then given their real name.
"""
from __future__ import annotations

import json
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import snapshot as sn
from nfl_gsplat.remote.config import Play
from nfl_gsplat.remote.snapshot import sha256_file
from nfl_gsplat.remote.transport import Transport
from nfl_gsplat.settings import REPO_ROOT, Settings

LISTING = REPO_ROOT / "configs" / "remote_inputs.yaml"
_SKIP = {".git", "__pycache__", ".gitkeep"}
_CHECKLIST = "docs/Reference/play-1-inputs.md"


@dataclass(frozen=True)
class Item:
    root: str           # data_root, third_party, checkout, or files (attachments, by hash)
    path: str
    sha256: str
    size: int


def _base(root: str, path: str, settings: Settings, repo: Path) -> tuple[Path, str]:
    """The laptop folder an item is in, and its path there."""
    if root == "data_root" and path.startswith("body_models/"):
        return settings.body_models, path.removeprefix("body_models/")
    return {"data_root": settings.data_root, "third_party": settings.third_party,
            "checkout": Path(repo), "files": Path(repo)}[root], path


def local_path(item: Item, settings: Settings, repo: Path) -> Path:
    base, rel = _base(item.root, item.path, settings, repo)
    return base / rel


class _Hashes:
    """SHA-256 by path, remembered on (size, mtime) so models are read once."""

    def __init__(self, file: Path):
        self.file = Path(file)
        try:
            self.known = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.known = {}
        self.seen: dict = {}

    def __call__(self, path: Path) -> str:
        st = path.stat()
        key, stamp = str(path), [st.st_size, st.st_mtime_ns]
        hit = self.known.get(key)
        digest = hit[2] if hit and hit[:2] == stamp else sha256_file(path)
        self.seen[key] = [*stamp, digest]
        return digest

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({**self.known, **self.seen}), encoding="utf-8")


def collect(play: Play, snap: sn.Snapshot, settings: Settings, repo: Path, listing: Path = LISTING,
            cache: Path | None = None) -> list[Item]:
    """Every file the run reads, with its hash. Stops, naming each one, if a required file is missing."""
    hashes = _Hashes(cache or settings.data_root / ".remote-hash-cache.json")
    found: dict[tuple[str, str], Item] = {}
    missing: list[str] = []

    def add(root: str, rel: str, file: Path) -> None:
        if (root, rel) not in found:                # a file can match more than one row
            found[root, rel] = Item(root, rel, hashes(file), file.stat().st_size)

    for clip in (play.sideline, play.endzone):
        rel = f"all22/{play.game}/{clip}"
        file = settings.data_root / rel
        if file.is_file():
            add("data_root", rel, file)
        else:
            missing.append(str(file))
    for row in yaml.safe_load(Path(listing).read_text(encoding="utf-8")):
        base, pattern = _base(row["root"], row["glob"], settings, repo)
        prefix = row["glob"][:len(row["glob"]) - len(pattern)]
        files = sorted(f for f in base.glob(pattern)
                       if f.is_file() and not _SKIP & set(f.relative_to(base).parts))
        if not files and row["required"]:
            missing.append(str(base / pattern))
        for f in files:
            add(row["root"], prefix + f.relative_to(base).as_posix(), f)
    if missing:
        raise SetupError(f"these inputs are not on this machine, so nothing was sent: {missing}. See {_CHECKLIST}.")
    hashes.save()
    return [*found.values()] + [Item("files", a.path, a.sha256, a.size) for a in snap.attachments]


def _upload(t: Transport, local: Path, accept: str, payload: dict) -> None:
    upload = f"incoming/{uuid.uuid4().hex}.part"
    t.put(local, upload)
    t.call(accept, {"upload": upload, **payload})


def send(t: Transport, items: list[Item], open_local: Callable[[Item], Path],
         progress: Callable[[Item], None] = lambda item: None) -> int:
    """Send what the PC does not have. Returns how many files were sent."""
    need = t.call("missing", {"items": [asdict(i) for i in items]})["items"]
    for row in need:
        item = Item(**row)
        progress(item)
        _upload(t, open_local(item), "accept", {"item": asdict(item)})
    return len(need)


def send_bundle(t: Transport, repo: Path, snap: sn.Snapshot) -> bool:
    """Send the code snapshot. False if the PC already has it."""
    if t.call("missing", {"items": [], "snapshot": snap.sha})["snapshot"]:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "snapshot.bundle"
        sn.bundle(repo, snap, file)
        _upload(t, file, "accept_bundle", {"sha": snap.sha, "sha256": sha256_file(file)})
    return True


def globs(listing: Path = LISTING) -> list[dict]:
    """The listing's patterns, so the PC can set aside inputs the laptop no longer has."""
    return [{"root": r["root"], "glob": r["glob"]} for r in yaml.safe_load(Path(listing).read_text(encoding="utf-8"))]
