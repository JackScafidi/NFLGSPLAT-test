"""Atomic writers (JSON, NPZ, pickle, Parquet, text) + a content-hash manifest.

ATOMIC. Every writer here writes to a temp file in the target's folder,
flushes and fsyncs it, then ``os.replace``s it over the target. A crash or a
power cut mid-write leaves the old file whole (or no file), never a truncated
one. That matters because the pipeline rewrites its inputs in place
(``tracks.parquet``, ``cameras.npz``, ``identity_resolved.pkl``) and the PC it
runs on is switched off from time to time: a half-written input is a stage
that cannot be resumed and an hour of GPU work lost.

The temp file is in the SAME folder so the rename never crosses a filesystem
(a cross-device rename is a copy, which is not atomic). On Windows
``os.replace`` fails while another process holds the target open; that is a
loud PermissionError, not a silent half-write.

Every stage writes a ``manifest.json`` next to its outputs with:

- ``inputs``:  {path: sha256} for each file it consumed
- ``outputs``: {path: sha256} for each file it produced
- ``config``:  OmegaConf resolved config snapshot
- ``stage``:   stage name (for debugging chained failures)

A stage can skip work if its manifest.inputs hashes still match the current
inputs on disk AND its outputs still exist. Run with ``--force`` to invalidate.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pickle
import tempfile
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, Iterator, Mapping

import numpy as np

if TYPE_CHECKING:
    import pandas as pd


def sha256_file(path: Path | str, chunk: int = 1 << 20) -> str:
    """Hex SHA-256 of a file, streamed."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


@contextlib.contextmanager
def atomic_open(path: Path | str, mode: str = "wb", *, encoding: str | None = None) -> Iterator[IO]:
    """Open a temp file beside ``path`` for writing; on a clean exit, fsync it
    and rename it over ``path``. On an exception the temp file is removed and
    ``path`` is untouched.

        with atomic_open(play / "identity_resolved.pkl") as fh:
            pickle.dump(blob, fh)
    """
    if "r" in mode or "a" in mode or "+" in mode:
        raise ValueError(f"atomic_open writes whole files; mode {mode!r} is not 'w' or 'wb'")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, mode, encoding=encoding if "b" not in mode else None) as f:
            yield f
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        # BaseException: a KeyboardInterrupt (the user's Ctrl-C mid-checkpoint)
        # must not leave a stray temp file either.
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    _fsync_dir(path.parent)


def _fsync_dir(folder: Path) -> None:
    """Make the rename itself durable (POSIX). Windows cannot open a folder for
    fsync, and NTFS journals the rename, so there it is skipped."""
    if os.name != "posix":
        return
    try:
        fd = os.open(str(folder), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write_bytes(path: Path | str, data: bytes) -> None:
    """Write ``data`` to a temp file in the same dir, then rename over ``path``."""
    with atomic_open(path, "wb") as f:
        f.write(data)


def atomic_write_text(path: Path | str, text: str, *, encoding: str = "utf-8") -> None:
    """``Path.write_text``, atomically."""
    atomic_write_bytes(path, text.encode(encoding))


def atomic_pickle(obj: Any, path: Path | str, *, protocol: int | None = None) -> None:
    """``pickle.dump(obj, open(path, "wb"))``, atomically. ``protocol`` defaults to
    pickle's default, so files stay readable by the same interpreters as before."""
    with atomic_open(path, "wb") as f:
        pickle.dump(obj, f, protocol=protocol)


def atomic_parquet(df: "pd.DataFrame", path: Path | str, **kwargs: Any) -> None:
    """``df.to_parquet(path, **kwargs)``, atomically (``index=False`` is the caller's call)."""
    with atomic_open(path, "wb") as f:
        df.to_parquet(f, **kwargs)


def atomic_npz(path: Path | str, *, compressed: bool = False, **arrays: np.ndarray) -> None:
    """``np.savez(path, **arrays)`` (or ``savez_compressed``), atomically. Writing
    through a file handle also stops NumPy appending ``.npz`` to a path that
    lacks it."""
    with atomic_open(path, "wb") as f:
        (np.savez_compressed if compressed else np.savez)(f, **arrays)


def write_json(path: Path | str, obj: Any, *, indent: int = 2) -> None:
    payload = json.dumps(obj, indent=indent, sort_keys=False, default=_json_default).encode("utf-8")
    atomic_write_bytes(path, payload)


def read_json(path: Path | str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_npz(path: Path | str, **arrays: np.ndarray) -> None:
    """Compressed NPZ, atomically (kept for its callers; see :func:`atomic_npz`)."""
    atomic_npz(path, compressed=True, **arrays)


def read_npz(path: Path | str) -> dict[str, np.ndarray]:
    data = np.load(path, allow_pickle=False)
    return {k: data[k] for k in data.files}


def _json_default(o: Any) -> Any:
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"Not JSON-serializable: {type(o).__name__}")


def manifest_path(stage_dir: Path | str) -> Path:
    return Path(stage_dir) / "manifest.json"


def write_manifest(
    stage_dir: Path | str,
    *,
    stage: str,
    inputs: Mapping[str, str],
    outputs: Mapping[str, str],
    config_snapshot: Mapping[str, Any] | None = None,
) -> None:
    write_json(
        manifest_path(stage_dir),
        {
            "stage": stage,
            "inputs": dict(inputs),
            "outputs": dict(outputs),
            "config": dict(config_snapshot) if config_snapshot else {},
        },
    )


def manifest_matches(
    stage_dir: Path | str,
    *,
    expected_inputs: Mapping[str, str],
) -> bool:
    """Return True iff ``manifest.json`` exists and its input hashes match
    ``expected_inputs`` AND every listed output file still exists."""
    mpath = manifest_path(stage_dir)
    if not mpath.exists():
        return False
    try:
        m = read_json(mpath)
    except (OSError, json.JSONDecodeError):
        return False
    if m.get("inputs") != dict(expected_inputs):
        return False
    for out_rel in m.get("outputs", {}):
        if not (Path(stage_dir) / out_rel).exists():
            return False
    return True
