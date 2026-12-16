"""05c's pose cache checkpoint: sharded, atomic, and checked against its inputs.

WHY. 05c (SMPLest-X over every tracked crop) is the pipeline's longest GPU
stage, and it checkpointed by rewriting the WHOLE cache to the final file
after every 8-frame batch, opened with ``"wb"``:

- a power cut during a checkpoint truncated the only copy, the resume guard
  read it as "unreadable" and started over, so the interruption cost the hour
  the checkpoint existed to save;
- the bytes written grew with the square of the play's length (batch k
  rewrites k batches);
- the cache is keyed by track id, and nothing tied it to the tracks it was
  posed from. After the ``link`` or ``identity`` stage re-ran (both rewrite
  ``tracks.parquet`` and change ids) a resumed run kept every old frame under
  ids that now name other men.

WHAT. Each batch is written once, atomically, to its own shard
(``<out>.shards/00001.pkl`` ...). Resume reads the final file (if any) and
then the shards. Every posed frame records a key: a hash of the boxes it was
posed from (track id and integer box per row, the same ints the crops use).
A cached frame counts as done only when its key matches the frame's rows in
the current ``tracks.parquet``; a frame whose rows changed is dropped and
posed again. Frames from a cache written before keys existed are kept as
they are, with a warning, so play 1's caches still resume. At the end the
final file is written atomically and the shards are removed.

The final file keeps its format (``cam``, ``stride``, ``frames``) and gains
``frame_keys``; every reader indexes ``["frames"]`` and ``.get("stride")``.
"""
from __future__ import annotations

import hashlib
import pickle
import shutil
from pathlib import Path
from typing import Iterable, Mapping

from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.io import atomic_pickle
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

SHARD_SUFFIX = ".shards"


def frame_key(rows: Iterable[tuple[int, float, float, float, float]]) -> str:
    """Hash of one frame's (track_id, x1, y1, x2, y2) rows, order-free. Boxes are
    truncated to ints as the crops are, so sub-pixel noise in a rewrite of the
    same detections does not force a re-pose."""
    items = sorted((int(t), int(x1), int(y1), int(x2), int(y2)) for t, x1, y1, x2, y2 in rows)
    h = hashlib.sha1()
    for it in items:
        h.update((",".join(map(str, it)) + ";").encode("ascii"))
    return h.hexdigest()


def frame_keys_of(df) -> dict[int, str]:
    """``{frame: frame_key}`` for a tracks table already filtered to one camera."""
    out: dict[int, str] = {}
    cols = ["track_id", "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"]
    for f, g in df.groupby("frame", sort=False):
        out[int(f)] = frame_key(g[cols].itertuples(index=False, name=None))
    return out


class PoseCheckpoint:
    """Load, extend and finish one camera's pose cache at ``out``."""

    def __init__(self, out: Path | str, cam: str, stride: int):
        self.out = Path(out)
        self.cam = str(cam)
        self.stride = int(stride)
        self.shard_dir = self.out.with_name(self.out.name + SHARD_SUFFIX)
        self.frames: dict[int, dict] = {}
        self.keys: dict[int, str] = {}
        self._next = 1

    # -- reading -------------------------------------------------------------
    def _absorb(self, blob: Mapping, source: Path) -> None:
        if blob.get("cam") != self.cam:
            raise SetupError(
                f"{source} holds {blob.get('cam')!r} frames but --cam is {self.cam!r}. "
                "Refusing to mix two cameras in one cache; delete it or choose another --out.")
        for f, v in blob.get("frames", {}).items():
            self.frames[int(f)] = v
        for f, k in (blob.get("frame_keys") or {}).items():
            self.keys[int(f)] = str(k)

    def load(self) -> "PoseCheckpoint":
        """The final file, then every shard in order. An unreadable shard costs that
        batch only (shards are written atomically, so this is disk damage)."""
        if self.out.exists():
            try:
                blob = pickle.load(open(self.out, "rb"))
            except Exception as exc:  # noqa: BLE001 - pickle has no single failure type
                # Written atomically since this module exists, so a bad final file is
                # either disk damage or a cache truncated by the old non-atomic writer.
                # Shards (if any) still hold their batches.
                _LOG.warning("pose cache %s is unreadable (%s: %s); keeping only its shards",
                             self.out, type(exc).__name__, exc)
            else:
                if blob:
                    self._absorb(blob, self.out)
        shards = sorted(self.shard_dir.glob("*.pkl")) if self.shard_dir.is_dir() else []
        for p in shards:
            try:
                blob = pickle.load(open(p, "rb"))
            except Exception as exc:  # noqa: BLE001
                _LOG.warning("checkpoint shard %s is unreadable (%s: %s); its frames are posed again",
                             p, type(exc).__name__, exc)
                continue
            self._absorb(blob, p)
        if shards:
            self._next = max(int(p.stem) for p in shards if p.stem.isdigit()) + 1 \
                if any(p.stem.isdigit() for p in shards) else len(shards) + 1
        return self

    def reconcile(self, current: Mapping[int, str]) -> dict:
        """Drop cached frames whose rows changed since they were posed.

        ``current`` = :func:`frame_keys_of` the camera's tracks today. Returns counts:
        ``kept`` frames whose key matches, ``stale`` dropped, ``unchecked`` legacy frames
        with no key (kept), ``gone`` cached frames with no rows today (dropped: their
        ids no longer exist).
        """
        stale = [f for f, k in self.keys.items() if f in current and current[f] != k]
        gone = [f for f in list(self.frames) if f not in current]
        for f in stale + gone:
            self.frames.pop(f, None)
            self.keys.pop(f, None)
        unchecked = [f for f in self.frames if f not in self.keys]
        if stale or gone:
            _LOG.warning("pose cache %s: %d frames posed from boxes that have since changed and %d "
                         "frames with no boxes today are dropped and posed again (a stage that "
                         "rewrites tracks.parquet ran after this cache was made)",
                         self.out.name, len(stale), len(gone))
        if unchecked:
            _LOG.warning("pose cache %s: %d frames predate the input check; kept as they are",
                         self.out.name, len(unchecked))
        return {"kept": len(self.keys), "stale": len(stale), "unchecked": len(unchecked),
                "gone": len(gone)}

    def done(self, wanted: Iterable[int]) -> set[int]:
        """Frames of ``wanted`` that need no posing: keyed (and so checked) or legacy."""
        return {int(f) for f in wanted if int(f) in self.keys or int(f) in self.frames}

    # -- writing -------------------------------------------------------------
    def add_batch(self, frames: Mapping[int, dict], keys: Mapping[int, str]) -> Path:
        """Merge a batch and write it, alone, as the next shard (atomically)."""
        for f, v in frames.items():
            self.frames[int(f)] = v
        for f, k in keys.items():
            self.keys[int(f)] = str(k)
        path = self.shard_dir / f"{self._next:05d}.pkl"
        atomic_pickle({"cam": self.cam, "stride": self.stride,
                       "frames": {int(f): v for f, v in frames.items()},
                       "frame_keys": {int(f): str(k) for f, k in keys.items()}}, path)
        self._next += 1
        return path

    def finish(self) -> Path:
        """Write the whole cache to ``out`` atomically, then remove the shards."""
        atomic_pickle({"cam": self.cam, "stride": self.stride,
                       "frames": dict(sorted(self.frames.items())),
                       "frame_keys": dict(sorted(self.keys.items()))}, self.out)
        if self.shard_dir.is_dir():
            shutil.rmtree(self.shard_dir)
        return self.out
