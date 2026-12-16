"""Validated Parquet and JSON I/O for play data folders.

ALL OR NOTHING. A play data folder is several files that must agree (the
joints name objects, the shares name joints, the meta bounds the frames). A
crash half way through rewriting them used to leave some files new, some old
and some deleted, which ``read()`` could not tell from a good folder.
``write()`` now commits the set in three steps:

1. Stage: every file is written and fsynced into a fresh hidden folder
   ``.play_data.staging-*`` inside the play data folder. A crash or an error
   here leaves the old files untouched; ``read()`` skips staging folders, and
   the next ``write()`` removes them.
2. Commit: the staging folder is renamed to ``.play_data.commit-*`` (one
   atomic rename, same filesystem). From here until step 3 ends the folder is
   mid-swap, and ``read()`` refuses it with the fix.
3. Swap: each staged file is ``os.replace``d onto its final name, files the
   new set no longer has are deleted, and the commit folder is removed last.

So a reader sees the old set, the new set, or a loud refusal; never a mix.
One writer per folder at a time (the pipeline has one); a reader running while
a write swaps files can still read a mix, which is not this module's case.
On Windows the renames work the same (same volume); folders cannot be
fsynced there and NTFS journals the renames, so that step is skipped.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import IO, Any, Callable

import pandas as pd

from nfl_gsplat.play_data.schema import (
    ALLOWED_EXTRA_FILES,
    OPTIONAL_TABLES,
    REQUIRED_FILES,
    PlayData,
    PlayDataError,
    validate,
)

_DATA_TABLE_FILES: tuple[str, ...] = ("objects.parquet", "joints.parquet") + tuple(
    f"{name}.parquet" for name in OPTIONAL_TABLES
)
_OWNED_FILES: frozenset[str] = frozenset(REQUIRED_FILES) | frozenset(_DATA_TABLE_FILES)
_ALLOWED_FILES: frozenset[str] = _OWNED_FILES | frozenset(ALLOWED_EXTRA_FILES)
_STAGING_PREFIX = ".play_data.staging-"
_COMMIT_PREFIX = ".play_data.commit-"


def _is_staging(entry: Path) -> bool:
    return entry.name.startswith(_STAGING_PREFIX) and entry.is_dir() and not entry.is_symlink()


def _is_commit(entry: Path) -> bool:
    return entry.name.startswith(_COMMIT_PREFIX)


def _fsync_dir(folder: Path) -> None:
    """Make renames in ``folder`` durable (POSIX). Windows cannot open a folder
    for fsync and NTFS journals renames, so there it is skipped. Same rule as
    ``nfl_gsplat.utils.io``; kept here so play data does not import the
    utils package (and its logging stack)."""
    if os.name != "posix":
        return
    fd = os.open(str(folder), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_synced(path: Path, fill: Callable[[IO[bytes]], None]) -> None:
    with open(path, "wb") as fh:
        fill(fh)
        fh.flush()
        os.fsync(fh.fileno())


def write(data: PlayData, out_dir: Path, *, overwrite: bool = False) -> Path:
    """Validate ``data`` and write its JSON and Parquet files into ``out_dir``,
    all or nothing (see the module docstring)."""
    validate(data)
    target = Path(out_dir)

    try:
        meta_text = json.dumps(data.meta, indent=2, allow_nan=False) + "\n"
    except (TypeError, ValueError) as exc:
        raise PlayDataError(
            f"meta.json: cannot serialize metadata to JSON ({exc}). Remove non-JSON or NaN values."
        ) from exc

    if target.exists():
        if not target.is_dir():
            raise PlayDataError(
                f"Output path {target} exists and is not a directory. Pass a directory path."
            )
        # A staging folder left by a crashed write holds no committed data.
        if any(not _is_staging(e) for e in target.iterdir()) and not overwrite:
            raise PlayDataError(
                f"Output directory {target} is not empty. Pass overwrite=True or write to a new directory."
            )

    target.mkdir(parents=True, exist_ok=True)
    for fname in sorted(_OWNED_FILES):
        if (target / fname).is_dir() and not (target / fname).is_symlink():
            raise PlayDataError(
                f"{target / fname} is a folder, so write() cannot put the file there. "
                "Move or delete that folder, then write again."
            )
    stale = [e for e in target.iterdir() if _is_staging(e) or _is_commit(e)]

    files: dict[str, Callable[[IO[bytes]], None]] = {
        "meta.json": lambda fh: fh.write(meta_text.encode("utf-8")),
    }
    tables: list[tuple[str, pd.DataFrame | None]] = [
        ("objects", data.objects),
        ("joints", data.joints),
        *((name, getattr(data, name)) for name in OPTIONAL_TABLES),
    ]
    for name, df in tables:
        if df is not None:
            files[f"{name}.parquet"] = lambda fh, df=df: df.to_parquet(fh, index=False)

    # 1. Stage. Any failure here leaves the folder as it was.
    staging = Path(tempfile.mkdtemp(dir=str(target), prefix=_STAGING_PREFIX))
    try:
        for fname, fill in files.items():
            _write_synced(staging / fname, fill)
        _fsync_dir(staging)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)  # never mask the real error
        raise

    # 2. Commit: one rename marks the folder mid-swap for readers.
    commit = target / (_COMMIT_PREFIX + staging.name[len(_STAGING_PREFIX):])
    try:
        os.replace(staging, commit)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    _fsync_dir(target)

    # 3. Swap the files in, drop owned files the new set lacks, then the markers.
    try:
        for fname in sorted(_OWNED_FILES):
            final = target / fname
            if fname in files:
                os.replace(commit / fname, final)
            elif final.is_file() or final.is_symlink():
                final.unlink()
        _fsync_dir(target)
    except OSError as exc:
        raise PlayDataError(
            f"{target}: swapping the new play data files in failed part way ({exc}); the folder now "
            f"mixes old and new files and read() refuses it while {commit.name} exists. Close any "
            "program holding a file in it open, then rerun play_data.write(..., overwrite=True)."
        ) from exc
    # The set is whole now. Leftovers of earlier crashed writes go first, this
    # write's marker last, so the folder reads as torn until all are gone.
    try:
        for old in stale:
            with contextlib.suppress(FileNotFoundError):
                if old.is_dir() and not old.is_symlink():
                    shutil.rmtree(old)
                else:
                    old.unlink()
        commit.rmdir()
        _fsync_dir(target)
    except OSError as exc:
        raise PlayDataError(
            f"{target}: the new play data files are in place, but removing the leftover write "
            f"folders failed ({exc}); read() refuses the folder while a {_COMMIT_PREFIX}* folder "
            "is in it. Delete the .play_data.* folders in it by hand."
        ) from exc

    return target


def _read_parquet(path: Path) -> pd.DataFrame:
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        raise PlayDataError(
            f"{path.name} in {path.parent}: failed to read Parquet ({exc}). "
            "Regenerate the file with play_data.write()."
        ) from exc


def read(play_data_dir: Path) -> PlayData:
    """Read and validate a play data folder, refusing unexpected or pickle files
    and a folder left mid-swap by an interrupted ``write()``."""
    src = Path(play_data_dir)
    if not src.exists():
        raise PlayDataError(
            f"Play data directory does not exist: {src}. Write play data with play_data.write() first."
        )
    if not src.is_dir():
        raise PlayDataError(
            f"Play data path is not a directory: {src}. Pass a play_data directory."
        )

    for entry in sorted(src.iterdir(), key=lambda p: p.name):
        if _is_staging(entry):
            continue  # a write that never committed; the files beside it are the last whole set
        if _is_commit(entry):
            raise PlayDataError(
                f"{src}: a play_data.write() was interrupted while swapping files in ({entry.name} "
                "is still there), so the folder may mix old and new files. Rerun "
                "play_data.write(..., overwrite=True) for this play."
            )
        if entry.suffix.lower() in {".pkl", ".pickle"}:
            raise PlayDataError(
                f"Unexpected file {entry.name!r} in {src}: pickles are not allowed in play data. "
                f"Remove {entry.name!r} and store data in JSON/Parquet only."
            )
        if entry.name not in _ALLOWED_FILES or entry.is_dir():
            raise PlayDataError(
                f"Unexpected entry {entry.name!r} in {src}; allowed files are {sorted(_ALLOWED_FILES)}. "
                f"Remove {entry.name!r} from the play data folder."
            )

    for req in REQUIRED_FILES:
        if not (src / req).is_file():
            raise PlayDataError(
                f"Missing required file {req!r} in {src}. Write a complete play data bundle with play_data.write()."
            )

    try:
        meta: Any = json.loads((src / "meta.json").read_text(encoding="utf-8"))
    except Exception as exc:
        raise PlayDataError(
            f"meta.json in {src}: invalid JSON ({exc}). Rewrite meta.json with schema.make_meta()."
        ) from exc

    objects = _read_parquet(src / "objects.parquet")
    joints = _read_parquet(src / "joints.parquet")
    optional: dict[str, pd.DataFrame | None] = {}
    for name in OPTIONAL_TABLES:
        path = src / f"{name}.parquet"
        optional[name] = _read_parquet(path) if path.is_file() else None

    data = PlayData(
        meta=meta,
        objects=objects,
        joints=joints,
        names=optional["names"],
        shares=optional["shares"],
        moves=optional["moves"],
        events=optional["events"],
        headings=optional["headings"],
    )
    validate(data)
    return data
