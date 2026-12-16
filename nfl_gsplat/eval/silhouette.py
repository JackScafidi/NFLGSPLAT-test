"""Silhouette ruler (F04): the DRAWN bodies' visible silhouettes against the film's person masks.

WHY. The joint ruler (eval.film_accuracy, F03) says where a body's joints are drawn against the
film's keypoints. It cannot see the body's extent: a body drawn too fat or too thin, a missing arm,
pads pushed sideways or a body standing 30 cm off its man all keep the joints close while the shape
is wrong. The film's person mask is the evidence for shape and extent, so this ruler compares, per
camera frame and drawn player, the pixels the render's mesh covers with the pixels the film's
segmenter gives that player.

WHAT IS COMPARED. ``P``: the drawn body's VISIBLE silhouette in the solved broadcast camera,
z-buffered against every other drawn body (05k ``--export-silhouettes``, render.raster), exactly the
meshes 05k draws (every timeline rule, pads and helmet applied). ``G``: the film mask of the same
player (scripts/05w, segment.person_masks; exclusive between players, with an uncertain set).
Occlusion is modelled on both sides, as MultiPly does with its depth-ordered layered rendering
(Jiang et al. CVPR 2024, arXiv 2406.01595, and Jiang et al. CVPR 2020, arXiv 2006.08586): the
comparison window Omega is the union of both masks' boxes dilated by ``WINDOW_PAD_PX`` MINUS

- film pixels whose owner is uncertain (two players' claims within a logit margin),
- film pixels owned by another player (the film shows someone else there),
- pixels where another DRAWN body is visible (the render shows someone else there).

So a body is neither punished nor credited for a neighbour; a neighbour drawn in the wrong place
shows up in that neighbour's own score. The excluded pixel counts are kept per row.

SCORES per (camera, frame, player), over Omega: IoU, precision ``|P&G|/|P|`` (low: drawn too big or
misplaced), recall ``|P&G|/|G|`` (low: drawn too small, a missing limb), Boundary IoU (Cheng et al.
CVPR 2021, arXiv 2103.16562) with a band of ``d = max(1, round(0.02 * box height))`` pixels (the
paper's default of 2 % of the image diagonal is ~44 px at 1080p, wider than a player, where it
degenerates to plain IoU), the boundary-AP style ``min(IoU, BIoU)``, the signed centroid offset of
``P`` from ``G`` and the height ratio of the two (a misplaced body has an offset and a ratio near 1; a
mis-sized one a ratio off 1), and the visible fraction ``|P| / |P unoccluded|``.

The headline gates rows to boxes at least ``MIN_BOX_PX`` tall and at least ``MIN_VISIBLE`` visible:
IoU on a 40 px or half-hidden player is mostly boundary noise (interior grows with area, boundary
with perimeter; Cheng et al. Sec. 3). With a second mask model (``ref`` masks, e.g. Mask R-CNN
against SAM 2) the agreement IoU between the two segmenters over the same Omega is reported as the
noise floor: a drawn body cannot be scored more exactly than two segmenters agree.

Pure numpy + OpenCV; runs on the CPU from the 05k export and the 05w cache.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from nfl_gsplat.render import raster as rs
from nfl_gsplat.segment.person_masks import NO_OWNER, UNCERTAIN, FrameMasks

EXPORT_VERSION: int = 1
WINDOW_PAD_PX: int = 8
BOUNDARY_FRACTION: float = 0.02
MIN_BOX_PX: float = 80.0
MIN_VISIBLE: float = 0.5
# A drop of a player's IoU this far below his own median over the play is listed (often an id swap).
DIP: float = 0.15
HEIGHT_BINS = (0.0, 80.0, 120.0, 160.0, np.inf)


# ---------------------------------------------------------------- the drawn side (05k export)

@dataclass(frozen=True)
class DrawnBody:
    """One drawn body in one camera frame: its visible silhouette and its silhouette with no other
    body in front, both ``[h, w]`` bool over the same window with top-left at image ``(x0, y0)``."""
    pid: int
    x0: int
    y0: int
    visible: np.ndarray
    full: np.ndarray

    def window(self, x0: int, y0: int, w: int, h: int, *, full: bool = False) -> np.ndarray:
        src = self.full if full else self.visible
        out = np.zeros((int(h), int(w)), bool)
        sh, sw = src.shape
        ax0, ay0 = max(self.x0, x0), max(self.y0, y0)
        ax1, ay1 = min(self.x0 + sw, x0 + w), min(self.y0 + sh, y0 + h)
        if ax1 > ax0 and ay1 > ay0:
            out[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] = src[ay0 - self.y0:ay1 - self.y0, ax0 - self.x0:ax1 - self.x0]
        return out


def _bbox(mask: np.ndarray):
    rows = np.flatnonzero(mask.any(axis=1))
    cols = np.flatnonzero(mask.any(axis=0))
    if len(rows) == 0:
        return None
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def drawn_silhouettes(meshes: dict, K, R, t, shape, *, pad: int = 2) -> dict[int, DrawnBody]:
    """``{pid: DrawnBody}`` for ``meshes`` ``{pid: (vertices [V, 3], faces [F, 3])}`` in one camera over an
    image of ``shape (H, W)``. One z-buffer over every body gives the visible silhouettes; a body whose
    projected box touches another body's is rasterised alone as well for its unoccluded silhouette
    (an isolated body's full silhouette is its visible one)."""
    H, W = int(shape[0]), int(shape[1])
    pids = list(meshes)
    boxes = {}
    for pid in pids:
        uv, _z = rs.project(meshes[pid][0], K, R, t)
        ok = np.isfinite(uv).all(axis=1)
        if not ok.any():
            continue
        lo = np.floor(uv[ok].min(axis=0)) - pad
        hi = np.ceil(uv[ok].max(axis=0)) + pad + 1
        x0, y0 = int(max(lo[0], 0)), int(max(lo[1], 0))
        x1, y1 = int(min(hi[0], W)), int(min(hi[1], H))
        if x1 > x0 and y1 > y0:
            boxes[pid] = (x0, y0, x1, y1)
    if not boxes:
        return {}
    order = [p for p in pids if p in boxes]
    ux0 = min(b[0] for b in boxes.values())
    uy0 = min(b[1] for b in boxes.values())
    ux1 = max(b[2] for b in boxes.values())
    uy1 = max(b[3] for b in boxes.values())
    frags = rs.rasterize([meshes[p] for p in order], K, R, t, (ux0, uy0, ux1 - ux0, uy1 - uy0))
    out = {}
    for i, pid in enumerate(order):
        x0, y0, x1, y1 = boxes[pid]
        vis = frags.body[y0 - uy0:y1 - uy0, x0 - ux0:x1 - ux0] == i
        touches = any(q != pid and not (b[2] <= x0 or b[0] >= x1 or b[3] <= y0 or b[1] >= y1)
                      for q, b in boxes.items())
        if touches:
            full = rs.rasterize([meshes[pid]], K, R, t, (x0, y0, x1 - x0, y1 - y0)).body == 0
        else:
            full = vis.copy()
        out[int(pid)] = DrawnBody(pid=int(pid), x0=x0, y0=y0, visible=vis, full=full | vis)
    return out


class SilhouetteExport:
    """05k's ``--export-silhouettes DIR``: ``DIR/<cam>/<camera frame:06d>.npz`` per camera frame plus
    ``DIR/index.json`` (timeline frame of each camera frame, teams, stitched members, camera offsets).
    Camera frames are the camera's own (endzone = timeline frame + clip offset), like the mask cache."""

    def __init__(self, root):
        self.root = Path(root)
        self.index: dict = {"version": EXPORT_VERSION, "frames": {}, "teams": {}, "members": {}, "offsets": {}}

    def path(self, cam: str, cam_frame: int) -> Path:
        return self.root / str(cam) / f"{int(cam_frame):06d}.npz"

    def write(self, cam: str, cam_frame: int, frame: int, bodies: dict[int, DrawnBody], shape) -> Path:
        pids = sorted(bodies)
        chunks, offsets = [], [0]
        for key in ("visible", "full"):
            for p in pids:
                a = getattr(bodies[p], key)
                chunks.append(np.asarray(a, bool).ravel())
                offsets.append(offsets[-1] + a.size)
        path = self.path(cam, cam_frame)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez_compressed(
            tmp, pid=np.asarray(pids, np.int64),
            origin=np.asarray([[bodies[p].x0, bodies[p].y0] for p in pids], np.int32).reshape(-1, 2),
            size=np.asarray([bodies[p].visible.shape for p in pids], np.int32).reshape(-1, 2),
            bits=np.packbits(np.concatenate(chunks)) if chunks else np.zeros(0, np.uint8),
            offsets=np.asarray(offsets, np.int64), shape=np.asarray(shape, np.int32),
            frame=np.asarray(int(frame)), version=np.asarray(EXPORT_VERSION))
        os.replace(tmp, path)
        self.index["frames"].setdefault(str(cam), {})[str(int(cam_frame))] = int(frame)
        return path

    def finish(self, *, teams: dict, members: dict, offsets: dict) -> Path:
        self.index["teams"] = {str(k): v for k, v in teams.items()}
        self.index["members"] = {str(k): sorted(int(m) for m in v) for k, v in members.items()}
        self.index["offsets"] = {str(k): int(v) for k, v in offsets.items()}
        self.root.mkdir(parents=True, exist_ok=True)
        p = self.root / "index.json"
        p.write_text(json.dumps(self.index, indent=1), encoding="utf-8")
        return p


def load_index(root) -> dict:
    p = Path(root) / "index.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} not found: run 05k with --export-silhouettes {root} first")
    d = json.loads(p.read_text(encoding="utf-8"))
    if int(d.get("version", -1)) != EXPORT_VERSION:
        raise ValueError(f"{p}: silhouette export version {d.get('version')}, this code reads {EXPORT_VERSION}")
    return d


def read_drawn(root, cam: str, cam_frame: int) -> tuple[int, tuple, dict[int, DrawnBody]] | None:
    """``(timeline frame, image shape, {pid: DrawnBody})`` of one exported camera frame, or None."""
    p = Path(root) / str(cam) / f"{int(cam_frame):06d}.npz"
    if not p.exists():
        return None
    with np.load(p, allow_pickle=False) as z:
        if int(z["version"]) != EXPORT_VERSION:
            raise ValueError(f"{p}: silhouette export version {int(z['version'])}, this code reads {EXPORT_VERSION}")
        pids, origin, size, off = z["pid"], z["origin"], z["size"], z["offsets"]
        n_bits = int(off[-1]) if len(off) else 0
        flat = np.unpackbits(z["bits"], count=n_bits).astype(bool) if n_bits else np.zeros(0, bool)
        shape = tuple(int(v) for v in z["shape"])
        frame = int(z["frame"])
    n = len(pids)
    out = {}
    for i in range(n):
        h, w = int(size[i, 0]), int(size[i, 1])
        out[int(pids[i])] = DrawnBody(pid=int(pids[i]), x0=int(origin[i, 0]), y0=int(origin[i, 1]),
                                      visible=flat[off[i]:off[i + 1]].reshape(h, w),
                                      full=flat[off[n + i]:off[n + i + 1]].reshape(h, w))
    return frame, shape, out


# ---------------------------------------------------------------- scores

def inner_boundary(mask: np.ndarray, d: int) -> np.ndarray:
    """``mask`` pixels within ``d`` px of its contour (Cheng et al.'s ``G_d & G``): the mask minus its
    erosion by a disc of radius ``d``. Pixels outside the array count as background."""
    import cv2

    m = np.asarray(mask, np.uint8)
    if not m.any():
        return np.zeros(m.shape, bool)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * d + 1, 2 * d + 1))
    padded = np.pad(m, d + 1)
    er = cv2.erode(padded, k, borderType=cv2.BORDER_CONSTANT, borderValue=0)[d + 1:-d - 1, d + 1:-d - 1]
    return m.astype(bool) & ~er.astype(bool)


def boundary_iou(P: np.ndarray, G: np.ndarray, d: int, keep: np.ndarray | None = None) -> float:
    """Boundary IoU of two masks with band ``d``, over the pixels in ``keep`` (all if None)."""
    bp, bg = inner_boundary(P, d), inner_boundary(G, d)
    if keep is not None:
        bp, bg = bp & keep, bg & keep
    u = (bp | bg).sum()
    return float((bp & bg).sum() / u) if u else np.nan


def _iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else np.nan


def score_body(drawn: DrawnBody, others: list[DrawnBody], film: FrameMasks, ids, *, ref: FrameMasks | None = None,
               pad: int = WINDOW_PAD_PX, boundary_fraction: float = BOUNDARY_FRACTION) -> dict | None:
    """One row of scores for one drawn body (see the module docstring), or None when the film has no
    mask for any of ``ids`` (the drawn player's detector ids)."""
    cand = [film.masks[i] for i in ids if i in film.masks and film.masks[i].mask.any()]
    if not cand:
        return None
    # a stitched body whose members both have a mask on this frame (a duplicate track): the one that
    # overlaps the drawn body most is its man
    H, W = film.shape

    def box_of(x0, y0, a):
        b = _bbox(a)
        return None if b is None else (x0 + b[0], y0 + b[1], x0 + b[2], y0 + b[3])

    pb = box_of(drawn.x0, drawn.y0, drawn.full)
    if pb is None:
        return None
    best, best_ov = cand[0], -1
    for c in cand:
        ov = (c.window(pb[0], pb[1], pb[2] - pb[0], pb[3] - pb[1])
              & drawn.window(pb[0], pb[1], pb[2] - pb[0], pb[3] - pb[1], full=True)).sum()
        if ov > best_ov:
            best, best_ov = c, ov
    gb = box_of(best.x0, best.y0, best.mask)
    x0 = max(min(pb[0], gb[0]) - pad, 0)
    y0 = max(min(pb[1], gb[1]) - pad, 0)
    x1 = min(max(pb[2], gb[2]) + pad, W)
    y1 = min(max(pb[3], gb[3]) + pad, H)
    w, h = x1 - x0, y1 - y0
    P = drawn.window(x0, y0, w, h)
    Pfull = drawn.window(x0, y0, w, h, full=True)
    G = best.window(x0, y0, w, h)
    labels = film.labels(x0, y0, w, h)
    own = np.isin(labels, list(ids))
    film_other = (labels != NO_OWNER) & (labels != UNCERTAIN) & ~own
    film_unsure = labels == UNCERTAIN
    drawn_other = np.zeros((h, w), bool)
    for o in others:
        drawn_other |= o.window(x0, y0, w, h)
    keep = ~(film_other | film_unsure | drawn_other)
    Pk, Gk = P & keep, G & keep
    inter = (Pk & Gk).sum()
    box_px = float(pb[3] - pb[1])
    d = max(1, int(round(boundary_fraction * box_px)))
    iou = _iou(Pk, Gk)
    biou = boundary_iou(P, G, d, keep)
    row = {"pid": int(drawn.pid), "film_id": int(best.pid), "box_px": box_px, "film_px": float(gb[3] - gb[1]),
           "drawn_area": int(Pk.sum()), "film_area": int(Gk.sum()),
           "iou": iou, "precision": float(inter / Pk.sum()) if Pk.sum() else np.nan,
           "recall": float(inter / Gk.sum()) if Gk.sum() else np.nan,
           "biou": biou, "biou_d": d, "min_iou_biou": float(np.nanmin([iou, biou])) if np.isfinite([iou, biou]).any() else np.nan,
           "visible": float(P.sum() / Pfull.sum()) if Pfull.sum() else np.nan,
           "drawn_outside_px": int((Pk & ~Gk).sum()), "film_outside_px": int((Gk & ~Pk).sum()),
           "excluded_film_other_px": int(film_other.sum()), "excluded_uncertain_px": int(film_unsure.sum()),
           "excluded_drawn_other_px": int(drawn_other.sum()),
           "height_ratio": float((pb[3] - pb[1]) / max(gb[3] - gb[1], 1)),
           "mask_score": float(best.score)}
    if Pk.any() and Gk.any():
        ry, rx = np.nonzero(Pk)
        gy, gx = np.nonzero(Gk)
        row["dx_px"], row["dy_px"] = float(rx.mean() - gx.mean()), float(ry.mean() - gy.mean())
    else:
        row["dx_px"] = row["dy_px"] = np.nan
    if ref is not None:
        rc = [ref.masks[i] for i in ids if i in ref.masks and ref.masks[i].mask.any()]
        if rc:
            R_ = max(rc, key=lambda c: (c.window(x0, y0, w, h) & G).sum()).window(x0, y0, w, h)
            row["ref_agreement_iou"] = _iou(R_ & keep, Gk)
        else:
            row["ref_agreement_iou"] = np.nan
    return row


def score(export_root, film_cache, *, cams=("sideline", "endzone"), ref_cache=None) -> tuple[pd.DataFrame, dict]:
    """Score every exported camera frame that has film masks. Returns ``(rows, coverage)``: one row per
    (camera, frame, drawn player) with a film mask, and per camera the counts of exported frames
    without film masks, drawn bodies with no film mask, and film masks of ids not drawn."""
    index = load_index(export_root)
    members = {int(k): [int(m) for m in v] for k, v in index.get("members", {}).items()}
    teams = {int(k): v for k, v in index.get("teams", {}).items()}
    rows, coverage = [], {}
    for cam in cams:
        frames = index.get("frames", {}).get(str(cam), {})
        no_film, drawn_no_mask, film_not_drawn = 0, 0, 0
        for cf_s, f in sorted(frames.items(), key=lambda kv: int(kv[0])):
            cf = int(cf_s)
            film = film_cache.read(cam, cf)
            if film is None:
                no_film += 1
                continue
            got = read_drawn(export_root, cam, cf)
            if got is None:
                continue
            _f, shape, bodies = got
            if tuple(shape) != tuple(film.shape):
                raise ValueError(f"{cam} frame {cf}: the silhouettes were drawn at {tuple(shape)} (cameras.npz) but "
                                 f"the film masks are {tuple(film.shape)} (the video): the two would be compared "
                                 "pixel for pixel at different scales. Re-solve the cameras on this video or "
                                 "re-run 05w on the video the cameras were solved on.")
            ref = ref_cache.read(cam, cf) if ref_cache is not None else None
            if ref is not None and tuple(ref.shape) != tuple(film.shape):
                raise ValueError(f"{cam} frame {cf}: reference masks are {tuple(ref.shape)}, film masks "
                                 f"{tuple(film.shape)}; run both mask models on the same video")
            drawn_ids = set()
            for pid, body in bodies.items():
                ids = members.get(pid, [pid])
                drawn_ids.update(ids)
                others = [b for q, b in bodies.items() if q != pid]
                r = score_body(body, others, film, ids, ref=ref)
                if r is None:
                    drawn_no_mask += 1
                    continue
                r.update({"cam": str(cam), "frame": int(f), "cam_frame": cf, "team": teams.get(pid, "")})
                rows.append(r)
            film_not_drawn += len(set(film.masks) - drawn_ids)
        coverage[str(cam)] = {"frames_without_film_masks": no_film, "drawn_without_film_mask": drawn_no_mask,
                              "film_masks_not_drawn": film_not_drawn}
    return pd.DataFrame(rows), coverage


def _stats(s: pd.Series) -> dict:
    s = s.dropna()
    if s.empty:
        return {"n": 0}
    return {"n": int(len(s)), "p50": round(float(s.median()), 3), "p10": round(float(s.quantile(0.1)), 3),
            "p90": round(float(s.quantile(0.9)), 3), "mean": round(float(s.mean()), 3)}


def dips(df: pd.DataFrame, *, drop: float = DIP) -> pd.DataFrame:
    """Rows whose IoU is more than ``drop`` below the same (camera, player)'s median IoU."""
    if df.empty:
        return df
    med = df.groupby(["cam", "pid"])["iou"].transform("median")
    return df[df["iou"] < med - drop]


def summarise(df: pd.DataFrame, *, live: tuple | None = None, coverage: dict | None = None,
              min_box_px: float = MIN_BOX_PX, min_visible: float = MIN_VISIBLE) -> dict:
    """Headline (gated) IoU, BIoU, precision and recall by camera; by box height bin, team and the live
    window; the segmenter agreement floor when present; worst players; IoU dips."""
    out: dict = {"metric": "drawn visible silhouette vs film person mask (05k export vs 05w)",
                 "gate": {"min_box_px": min_box_px, "min_visible": min_visible}, "by_cam": {}}
    out["coverage"] = coverage or {}
    if df.empty:
        return out
    gated = (df["box_px"] >= min_box_px) & (df["visible"] >= min_visible)
    for cam, g in df.groupby("cam"):
        gg = g[gated.loc[g.index]]
        d = {k: _stats(gg[k]) for k in ("iou", "biou", "min_iou_biou", "precision", "recall")}
        d["height_ratio"] = _stats(gg["height_ratio"])
        d["offset_px"] = {"dx": _stats(gg["dx_px"]), "dy": _stats(gg["dy_px"])}
        d["rows"] = {"all": int(len(g)), "gated": int(len(gg))}
        bins = pd.cut(g["box_px"], HEIGHT_BINS, right=False)
        d["by_height"] = {f"{int(iv.left)}-{'' if np.isinf(iv.right) else int(iv.right)}px": _stats(gb_["iou"])
                          for iv, gb_ in g.groupby(bins, observed=True)}
        d["by_team"] = {str(t or "unknown"): _stats(gt["iou"]) for t, gt in gg.groupby("team")}
        if live is not None:
            gl = gg[(gg["frame"] >= live[0]) & (gg["frame"] <= live[1])]
            d["live"] = {"frames": [int(live[0]), int(live[1])], "iou": _stats(gl["iou"])}
        if "ref_agreement_iou" in gg:
            d["segmenter_agreement_iou"] = _stats(gg["ref_agreement_iou"])
        out["by_cam"][str(cam)] = d
    g_all = df[gated]
    worst = g_all.groupby(["cam", "pid"])["iou"].median().sort_values().head(10)
    out["worst_players"] = [{"cam": str(c), "pid": int(p), "iou": round(float(v), 3)} for (c, p), v in worst.items()]
    dp = dips(g_all)
    out["dips"] = {"n": int(len(dp)), "first": [{"cam": str(r.cam), "frame": int(r.frame), "pid": int(r.pid),
                                                "iou": round(float(r.iou), 3)} for r in dp.head(20).itertuples()]}
    return out
