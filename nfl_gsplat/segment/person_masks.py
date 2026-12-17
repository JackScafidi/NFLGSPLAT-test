"""Person masks from the film, one per tracked player, cached on disk per camera frame.

WHY. Two consumers need to know which film pixels belong to which player:

- the silhouette ruler (eval.silhouette, F04) scores a drawn body's visible silhouette against the
  film's mask of the same player inside its tracked box;
- the footage textures (compositing.team_texture, F05) sample colour only where the film shows that
  player, so turf, a teammate's arm or the ball never paint onto a jersey.

A box is not a mask: at 140 px a player fills about a third of his box, the rest is turf and the
neighbours he overlaps on the line. A segmenter prompted with the tracked box is what turns the
tracker's boxes into per-pixel ownership.

OWNERSHIP IS EXCLUSIVE. Box-prompted segmenters decode every box separately, so two overlapping
players' masks both claim the pixels where they overlap (SAM 2's own paper lists crowds and
same-uniform neighbours as failure modes, arXiv 2408.00714 Sec. 7). ``exclusive_masks`` resolves
this the way SAM 2's video model does (``_apply_non_overlapping_constraints``: per-pixel argmax over
objects) and adds an UNCERTAIN set: pixels where the best and second-best logits are within
``margin`` of each other. Consumers ignore uncertain pixels instead of guessing.

CACHE. ``<play-dir>/person_masks/<model>/<cam>/<camera frame:06d>.npz``, one file per camera frame,
written atomically, so a run can stop and resume and a consumer can read single frames. Frames are
the camera's OWN frame numbers (the endzone is not shifted by the clip offset here; the consumer
shifts, as eval.film_accuracy does). Each file holds, for N players:

    pid [N] int64, origin [N, 2] int32 (x0, y0 of each mask in image pixels), size [N, 2] int32
    (h, w), score [N] float32, bits uint8 (every mask's then every uncertain set's pixels, row-major,
    np.packbits), offsets [2N + 1] int64 (bit offsets into bits), shape [2] int32 (image H, W),
    model str, version int.

The model that makes the masks (SAM 2, Mask R-CNN) is chosen by the caller (scripts/05w); this
module only stores, reads and resolves them, so it needs neither torch nor weights.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

CACHE_VERSION: int = 1
# Logit margin below which the best owner of a pixel is not trusted (SAM logits are log-odds; 1.0 is
# a factor e between the two claims).
UNCERTAIN_MARGIN: float = 1.0
NO_OWNER: int = -1
UNCERTAIN: int = -2


@dataclass(frozen=True)
class BoxMask:
    """One player's mask: ``mask [h, w]`` bool placed with its top-left pixel at image ``(x0, y0)``;
    ``uncertain [h, w]`` bool marks pixels whose owner is ambiguous (never also in ``mask``)."""
    pid: int
    x0: int
    y0: int
    mask: np.ndarray
    score: float = 1.0
    uncertain: np.ndarray | None = None

    @property
    def box(self) -> tuple[int, int, int, int]:
        """``(x0, y0, x1, y1)`` of the stored window, exclusive end."""
        h, w = self.mask.shape
        return self.x0, self.y0, self.x0 + w, self.y0 + h

    def window(self, x0: int, y0: int, w: int, h: int, *, uncertain: bool = False) -> np.ndarray:
        """``[h, w]`` bool: the mask (or its uncertain set) in any image window, False outside."""
        src = self.mask if not uncertain else self.uncertain
        out = np.zeros((int(h), int(w)), bool)
        if src is None:
            return out
        sh, sw = src.shape
        ax0, ay0 = max(self.x0, x0), max(self.y0, y0)
        ax1, ay1 = min(self.x0 + sw, x0 + w), min(self.y0 + sh, y0 + h)
        if ax1 <= ax0 or ay1 <= ay0:
            return out
        out[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = src[ay0 - self.y0:ay1 - self.y0, ax0 - self.x0:ax1 - self.x0]
        return out


@dataclass
class FrameMasks:
    """Every player's mask in one camera frame."""
    cam: str
    frame: int
    shape: tuple[int, int]
    model: str
    masks: dict[int, BoxMask] = field(default_factory=dict)

    def labels(self, x0: int, y0: int, w: int, h: int) -> np.ndarray:
        """``[h, w]`` int64 over an image window: the owning pid, ``NO_OWNER`` (-1) or ``UNCERTAIN`` (-2).
        Masks from ``exclusive_masks`` never overlap; if stored masks do (a hand-made cache), the
        overlap is marked uncertain rather than given to either player."""
        out = np.full((int(h), int(w)), NO_OWNER, np.int64)
        claims = np.zeros((int(h), int(w)), np.int32)
        unsure = np.zeros((int(h), int(w)), bool)
        for pid, m in self.masks.items():
            win = m.window(x0, y0, w, h)
            out[win] = pid
            claims += win
            unsure |= m.window(x0, y0, w, h, uncertain=True)
        out[(claims > 1) | (unsure & (claims == 0))] = UNCERTAIN
        return out


def exclusive_masks(logits, shape, *, margin: float = UNCERTAIN_MARGIN, scores=None) -> dict[int, BoxMask]:
    """Resolve overlapping per-player logit maps into exclusive masks.

    ``logits`` is ``[(pid, x0, y0, logit [h, w] float), ...]``: each player's log-odds over its own image
    window (a box prompt's output cropped to the padded box; outside its window a player claims
    nothing). A pixel goes to the player with the highest logit if that logit is above 0; it is
    UNCERTAIN instead when a second player's logit is above 0 and within ``margin`` of the best.
    ``shape`` ``(H, W)`` clips the windows to the image. Returns ``{pid: BoxMask}`` over each player's
    own window, with ``score`` from ``scores`` ``{pid: float}`` (default 1)."""
    H, W = int(shape[0]), int(shape[1])
    items = []
    for pid, x0, y0, lg in logits:
        lg = np.asarray(lg, np.float32)
        h, w = lg.shape
        cx0, cy0 = max(int(x0), 0), max(int(y0), 0)
        cx1, cy1 = min(int(x0) + w, W), min(int(y0) + h, H)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        items.append((int(pid), cx0, cy0, lg[cy0 - int(y0):cy1 - int(y0), cx0 - int(x0):cx1 - int(x0)]))
    out: dict[int, BoxMask] = {}
    if not items:
        return out
    ux0 = min(i[1] for i in items)
    uy0 = min(i[2] for i in items)
    ux1 = max(i[1] + i[3].shape[1] for i in items)
    uy1 = max(i[2] + i[3].shape[0] for i in items)
    best = np.full((uy1 - uy0, ux1 - ux0), -np.inf, np.float32)
    second = np.full_like(best, -np.inf)
    owner = np.full(best.shape, -1, np.int64)
    for k, (_pid, x0, y0, lg) in enumerate(items):
        sl = (slice(y0 - uy0, y0 - uy0 + lg.shape[0]), slice(x0 - ux0, x0 - ux0 + lg.shape[1]))
        b, s, o = best[sl], second[sl], owner[sl]
        top = lg > b
        s[:] = np.where(top, b, np.maximum(s, lg))
        b[:] = np.where(top, lg, b)
        o[:] = np.where(top, k, o)
    claimed = best > 0
    # second > 0 implies both logits are finite (no -inf - -inf where no window reaches)
    unsure = claimed & (second > 0)
    unsure[unsure] = (best[unsure] - second[unsure]) < margin
    for k, (pid, x0, y0, lg) in enumerate(items):
        sl = (slice(y0 - uy0, y0 - uy0 + lg.shape[0]), slice(x0 - ux0, x0 - ux0 + lg.shape[1]))
        mine = (owner[sl] == k) & claimed[sl]
        # uncertain pixels this player had a claim on (its logit above 0)
        unc = unsure[sl] & (lg > 0)
        out[pid] = BoxMask(pid=pid, x0=x0, y0=y0, mask=mine & ~unc, uncertain=unc,
                           score=float((scores or {}).get(pid, 1.0)))
    return out


class MaskCache:
    """The on-disk cache of one mask model's masks for one play (see the module docstring)."""

    def __init__(self, play_dir, model: str):
        if not model or "/" in model or "\\" in model:
            raise ValueError(f"mask model name {model!r} must be a plain folder name")
        self.model = model
        self.root = Path(play_dir) / "person_masks" / model

    def path(self, cam: str, frame: int) -> Path:
        return self.root / str(cam) / f"{int(frame):06d}.npz"

    def has(self, cam: str, frame: int) -> bool:
        return self.path(cam, frame).exists()

    def frames(self, cam: str) -> list[int]:
        d = self.root / str(cam)
        if not d.exists():
            return []
        return sorted(int(p.stem) for p in d.glob("*.npz") if p.stem.isdigit())

    def write(self, fm: FrameMasks) -> Path:
        pids = sorted(fm.masks)
        ms = [fm.masks[p] for p in pids]
        chunks, offsets = [], [0]
        for m in ms:
            chunks.append(np.asarray(m.mask, bool).ravel())
            offsets.append(offsets[-1] + m.mask.size)
        for m in ms:
            u = np.zeros(m.mask.shape, bool) if m.uncertain is None else np.asarray(m.uncertain, bool)
            if u.shape != m.mask.shape:
                raise ValueError(f"player {m.pid}: uncertain set {u.shape} != mask {m.mask.shape}")
            chunks.append(u.ravel())
            offsets.append(offsets[-1] + u.size)
        bits = np.packbits(np.concatenate(chunks)) if chunks else np.zeros(0, np.uint8)
        path = self.path(fm.cam, fm.frame)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez_compressed(
            tmp, pid=np.asarray(pids, np.int64),
            origin=np.asarray([[m.x0, m.y0] for m in ms], np.int32).reshape(-1, 2),
            size=np.asarray([m.mask.shape for m in ms], np.int32).reshape(-1, 2),
            score=np.asarray([m.score for m in ms], np.float32), bits=bits,
            offsets=np.asarray(offsets, np.int64), shape=np.asarray(fm.shape, np.int32),
            model=np.asarray(fm.model), version=np.asarray(CACHE_VERSION))
        os.replace(tmp, path)
        return path

    def read(self, cam: str, frame: int) -> FrameMasks | None:
        """The frame's masks, or None if the frame was never segmented. Raises on a file this code
        cannot read (another version, another model) rather than guessing."""
        path = self.path(cam, frame)
        if not path.exists():
            return None
        with np.load(path, allow_pickle=False) as z:
            version = int(z["version"])
            if version != CACHE_VERSION:
                raise ValueError(f"{path}: mask cache version {version}, this code reads {CACHE_VERSION}; "
                                 f"re-run scripts/05w_person_masks.py --model {self.model} --no-resume")
            model = str(z["model"])
            if model != self.model:
                raise ValueError(f"{path} was written by mask model {model!r}, not {self.model!r}")
            pids, origin, size = z["pid"], z["origin"], z["size"]
            score, off = z["score"], z["offsets"]
            n_bits = int(off[-1]) if len(off) else 0
            flat = np.unpackbits(z["bits"], count=n_bits).astype(bool) if n_bits else np.zeros(0, bool)
            shape = tuple(int(v) for v in z["shape"])
        n = len(pids)
        masks = {}
        for i in range(n):
            h, w = int(size[i, 0]), int(size[i, 1])
            m = flat[off[i]:off[i + 1]].reshape(h, w)
            u = flat[off[n + i]:off[n + i + 1]].reshape(h, w)
            masks[int(pids[i])] = BoxMask(pid=int(pids[i]), x0=int(origin[i, 0]), y0=int(origin[i, 1]),
                                          mask=m, score=float(score[i]), uncertain=u)
        return FrameMasks(cam=str(cam), frame=int(frame), shape=shape, model=model, masks=masks)
