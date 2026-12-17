"""The field as the footage shows it, warped onto the ground plane.

WHY. The procedural field is flat green with white lines. The real one has
the night lighting gradient, painted end zones, logos, wear and the exact
paint, and the render reads as "that stadium" only with them. The
calibration already says where every image pixel meets the ground.

WHAT. For each frame, the ground plane (Z = 0) maps to the image by the
homography ``K [r1 r2 t]``; the frame is warped onto the field's texture
grid (the same extent and metres-per-pixel as procedural_field) and
texels are kept where the ray comes from in front of the camera, lands
inside the frame, and a texel covers at least ``min_px2`` square pixels
(the far field is foreshortened into nothing). A camera with a radial lens
(CameraTrack.lens) maps the ground through the homography and then the lens, so each
texel reads the film pixel the lens put it on.

What may not reach the turf, and how it is kept out:

* Bodies. Detected person boxes are masked in image space (``people_mask``),
  and a texel is only taken where its whole bilinear footprint is outside
  every box (``warp_frame``).
* Shadows. Stadium light banks sit 25-45 deg above the pitch (UEFA lighting
  guide), so each player throws several soft shadows of 2-4 m around the
  feet, on the ground outside the box. Each box's foot point is mapped
  onto the ground and a footprint is stamped there in texels: a disc of
  ``SHADOW_RADIUS_M`` (the overlap of every bank's leg shadows) unioned with
  a template measured from the play itself (``shadow_template``: the mean
  darkening around all feet against a first robust estimate), which
  captures the real light directions without knowing them.
* Whatever is left (a missed detection, a lineman who stands still): the
  per-texel estimate is the shortest half of the samples by luminance
  (``shorth_texture``, Rousseeuw's LMS location), which ignores up to half
  of the samples however far off they are, where the median drifts toward
  one-sided outliers.

Where fewer than ``min_count`` frames saw a texel inside the seen field (a
lineman stood there the whole time a camera looked), ``fill_holes`` fills
it from the neighbouring turf by normalised convolution and redraws the
regulation paint in the footage's paint colour; ``composite`` feathers the
footage against the procedural field only at its outer edge.

Calibration jitter blurs the paint by its reprojection error (5-9 px after
refinement), so the lines are softer than the procedural ones; the turf is
right.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from nfl_gsplat.field.procedural_field import texture_extent
from nfl_gsplat.utils.io import atomic_npz
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

MIN_PX2: float = 0.2          # square image pixels per texel; below this the ground is smeared
MIN_COUNT: int = 8            # frames that must have seen a texel for its estimate to count
FEATHER_PX: int = 16          # seam between footage and procedural, in texels (~2 m)
MAX_STACK_BYTES = 1_500_000_000

# Shadows. A 1.9 m player under a light bank 45 deg up throws a 1.9 m shadow,
# under one 25 deg up a 4.1 m one (UEFA: luminaires 25-45 deg above the
# pitch centre). The disc is the part every bank shares (the legs' shadows
# overlap within ~1.5 m of the feet, the darkest part); the lobes beyond it
# depend on where the banks are and come from SHADOW_WINDOW_M of measured
# darkening around the feet, thresholded at SHADOW_DARKEN.
SHADOW_RADIUS_M: float = 1.5
SHADOW_WINDOW_M: float = 8.0
# 6 %: one of four banks blocked darkens the ground by ~15-25 %, averaged
# over feet jitter the lobes measure ~10 %; the mean over thousands of feet
# has noise far below 1 %, and neighbours' shadows in a formation add a
# broad halo of 2-4 %. 6 % keeps the lobes and drops the halo.
SHADOW_DARKEN: float = 0.06
SHADOW_MIN_SAMPLES: int = 30  # (frame, foot) samples an offset needs before its darkening counts
# The measured lobes are grown by this before they are stamped: the edge of
# a soft shadow just under the threshold, and the box's bottom-centre jitter
# of a few pixels, are still in every frame of a player who stands still.
SHADOW_MARGIN_M: float = 0.25

FILL_MAX_M: float = 4.0       # holes narrower than twice this are filled from the neighbouring turf
GAIN_RANGE: tuple[float, float] = (0.5, 2.0)

_LUMA_BGR = (29, 150, 77)     # Rec. 601 luma weights x 256, BGR order; max 65280 fits uint16
_INVALID = np.uint16(65535)


def ground_homography(K, R, t) -> np.ndarray:
    """``[3, 3]`` mapping ground-plane points ``(x, y, 1)`` to image ``(u, v, w)``."""
    R = np.asarray(R, np.float64)
    return np.asarray(K, np.float64) @ np.column_stack([R[:, 0], R[:, 1], np.asarray(t, np.float64)])


def texel_to_ground(res_m: float, extent) -> np.ndarray:
    """``[3, 3]`` mapping texture pixel ``(col, row, 1)`` to ground ``(x, y, 1)``,
    texel centres, in procedural_field's convention (x right, y up the image)."""
    x_min, _x_max, _y_min, y_max = extent
    return np.array([[res_m, 0.0, x_min + 0.5 * res_m],
                     [0.0, -res_m, y_max - 0.5 * res_m],
                     [0.0, 0.0, 1.0]])


def texture_shape(res_m: float, extent) -> tuple[int, int]:
    x_min, x_max, y_min, y_max = extent
    return int(round((y_max - y_min) / res_m)), int(round((x_max - x_min) / res_m))


BOX_DILATE: float = 0.15      # a person box grown by this fraction before it is masked


def people_mask(shape, boxes, *, dilate: float = BOX_DILATE) -> np.ndarray:
    """``[H, W]`` bool, True inside any (dilated) person box. Detected boxes
    are masked out of every frame, so a texel only samples frames where
    nobody stood on it; the shadows on the ground outside the box are the
    footprint's job (``foot_points``, ``stamp``)."""
    m = np.zeros(shape[:2], bool)
    h, w = shape[:2]
    for x1, y1, x2, y2 in boxes:
        bw, bh = (x2 - x1) * dilate, (y2 - y1) * dilate
        xa, xb = int(max(0, np.floor(x1 - bw))), int(min(w, np.ceil(x2 + bw)))
        ya, yb = int(max(0, np.floor(y1 - bh))), int(min(h, np.ceil(y2 + bh)))
        if xb > xa and yb > ya:
            m[ya:yb, xa:xb] = True
    return m


def _mip_matrix(level: int) -> np.ndarray:
    """Level-0 pixel -> level-``level`` pixel of a pyrDown pyramid (pixel
    centres: x0 = 2^l x_l + (2^l - 1) / 2)."""
    s = 0.5 ** level
    o = -(1.0 - s) / 2.0
    return np.array([[s, 0.0, o], [0.0, s, o], [0.0, 0.0, 1.0]])


def _warp_mip(img, M, size, lam, interp):
    """``img`` warped by texel->image ``M`` from the level ``lam`` (per
    texel, fractional) of its Gaussian pyramid, blended linearly between
    the two nearest levels: trilinear mip-mapping (Williams 1983)."""
    import cv2

    top = int(np.ceil(float(np.max(lam)))) if lam.size else 0
    pyr = [img]
    for _ in range(top):
        pyr.append(cv2.pyrDown(pyr[-1]))
    out = None
    for lvl, im in enumerate(pyr):
        wgt = np.clip(1.0 - np.abs(lam - lvl), 0.0, 1.0).astype(np.float32)
        if lvl == 0:
            wgt[lam <= 0] = 1.0
        if not wgt.any():
            continue
        wl = cv2.warpPerspective(im, _mip_matrix(lvl) @ M, size, flags=interp | cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=0).astype(np.float32)
        term = wl * (wgt[..., None] if wl.ndim == 3 else wgt)
        out = term if out is None else out + term
    return out


def warp_frame(image, K, R, t, *, res_m: float, extent=None, min_px2: float = MIN_PX2, boxes=None,
               prefilter: bool = False, dist=None):
    """``(texture [H, W, 3] uint8, valid [H, W] bool)`` of one frame on the
    ground grid; texels whose sample touches a person box in ``boxes`` are
    not valid. ``prefilter`` samples each texel from the pyramid level that
    matches its footprint (a texel near the camera covers many pixels, and a
    2x2 bilinear sample of them aliases grass and 4-inch paint).

    ``dist = (k1, k2)`` is the film camera's radial lens at this frame
    (CameraTrack.distortion). The ground then maps to the film through the
    homography AND the lens, so each texel reads the pixel the lens actually put
    it on; a pinhole read of a barrel-distorted frame puts the paint of the
    frame's edges metres off. None is the pinhole homography, unchanged. The
    lens path has no ``prefilter`` (a lens with ``prefilter=True`` raises)."""
    import cv2

    extent = texture_extent() if extent is None else extent
    h, w = texture_shape(res_m, extent)
    M = ground_homography(K, R, t) @ texel_to_ground(res_m, extent)     # texel -> image
    img = np.ascontiguousarray(np.asarray(image))
    if dist is not None and (float(dist[0]) != 0.0 or float(dist[1]) != 0.0):
        if prefilter:
            raise ValueError("warp_frame: prefilter (05l --prefilter) is not implemented for a camera with a lens "
                             "(cameras.npz <cam>_lens or lens.json); rerun without --prefilter, or delete lens.json "
                             "for pinhole cameras.")
        return _warp_frame_lens(img, M, K, float(dist[0]), float(dist[1]), (w, h), min_px2, boxes)
    cols, rows = np.meshgrid(np.arange(w, dtype=np.float64), np.arange(h, dtype=np.float64))
    p = np.stack([cols, rows, np.ones_like(cols)], axis=-1) @ M.T           # [H, W, 3]
    wgt = p[..., 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        u, v = p[..., 0] / wgt, p[..., 1] / wgt
        px2 = np.abs(np.linalg.det(M)) / np.abs(wgt) ** 3                # image area per texel
    ih, iw = img.shape[:2]
    valid = (wgt > 0) & (u >= 0) & (u <= iw - 1) & (v >= 0) & (v <= ih - 1) & (px2 >= min_px2)
    lam = None
    if prefilter:
        # Level = log2 of the texel's side in pixels; capped where the frame ends.
        with np.errstate(divide="ignore", invalid="ignore"):
            lam = np.where(valid, 0.5 * np.log2(np.maximum(px2, 1.0)), 0.0)
        lam = np.clip(np.nan_to_num(lam), 0.0, max(0.0, np.floor(np.log2(min(ih, iw))) - 3))
        # A coarse level's sample reaches 2^lam pixels out: not past the frame edge. A fractional lam also
        # blends in the next level up (weight lam - floor), whose sample reaches 2^ceil(lam).
        reach = 2.0 ** np.ceil(lam)
        valid &= (u >= reach - 1) & (u <= iw - reach) & (v >= reach - 1) & (v <= ih - reach)
        warped = np.clip(np.rint(_warp_mip(img, M, (w, h), lam, cv2.INTER_LINEAR)), 0, 255).astype(np.uint8)
    else:
        warped = cv2.warpPerspective(img, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    if boxes is not None and len(boxes):
        # The colour is a bilinear blend of 2x2 pixels; warping the free mask
        # the same way and keeping only fully free texels (255) means no
        # texel blends in a box pixel. Nearest-neighbour (as before) kept
        # texels whose 2x2 straddled the box edge. With the prefilter the
        # mask goes through the same pyramid, so it is as wide as the sample.
        free = np.where(people_mask(img.shape, boxes), 0, 255).astype(np.uint8)
        if lam is not None:
            valid &= _warp_mip(free, M, (w, h), lam, cv2.INTER_LINEAR) >= 254.5
        else:
            free_w = cv2.warpPerspective(free, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            valid &= free_w == 255
    return warped, valid


BOX_GAP_FRAMES: int = 32      # video frames (~1 s) a track's box is held across a missed detection


def fill_box_gaps(df, *, max_gap: int = BOX_GAP_FRAMES):
    """``df`` (tracks.parquet rows) plus a linearly interpolated box for every
    video frame a track skips, when the gap is at most ``max_gap`` frames.

    A set lineman whose detection drops out on a few sampled frames is
    otherwise unmasked exactly there, and if that happens on half his
    frames the estimate takes him. The track says he was there; the box
    between its two observations is where. Rows are keyed by camera and
    ``global_player_id`` (``track_id`` where that is -1); unlinked
    re-detections (both -1) are left as they are. New rows carry
    ``conf = NaN`` so nothing downstream mistakes them for detections."""
    import pandas as pd

    cols = ["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"]
    if max_gap <= 1 or not len(df):
        return df
    if "global_player_id" not in df and "track_id" not in df:
        _LOG.warning("tracks have neither global_player_id nor track_id: no box gaps held")
        return df
    none = np.full(len(df), -1, np.int64)
    gid = df["global_player_id"].to_numpy(np.int64) if "global_player_id" in df else none
    tid = df["track_id"].to_numpy(np.int64) if "track_id" in df else none
    key = np.where(gid >= 0, gid, -1 - tid)                       # disjoint from player ids
    linked = (gid >= 0) | (tid >= 0)
    work = df.loc[linked, ["cam", "frame"] + cols].assign(_key=key[linked])
    extra = []
    for (cam, _k), g in work.groupby(["cam", "_key"], sort=False):
        g = g.groupby("frame", as_index=False)[cols].mean().sort_values("frame")
        fr = g["frame"].to_numpy(np.int64)
        gaps = np.diff(fr)
        for i in np.flatnonzero((gaps > 1) & (gaps <= max_gap)):
            f0, f1 = fr[i], fr[i + 1]
            mid = np.arange(f0 + 1, f1)
            w = ((mid - f0) / (f1 - f0))[:, None]
            b = (1 - w) * g[cols].to_numpy()[i] + w * g[cols].to_numpy()[i + 1]
            extra.append(pd.DataFrame({"cam": cam, "frame": mid, **{c: b[:, j] for j, c in enumerate(cols)}}))
    if not extra:
        return df
    add = pd.concat(extra, ignore_index=True)
    add["conf"] = np.nan
    return pd.concat([df, add], ignore_index=True)


def foot_points(boxes, K, R, t) -> np.ndarray:
    """``[N, 2]`` ground ``(x, y)`` of each box's bottom centre, through the
    inverse ground homography; NaN where the ray misses the ground in front
    of the camera. The texture is warped by the same homography, so a foot
    lands where the warped frame shows it whatever the calibration error."""
    b = np.asarray(boxes, np.float64).reshape(-1, 4)
    if not len(b):
        return np.zeros((0, 2))
    uv1 = np.column_stack([(b[:, 0] + b[:, 2]) / 2.0, b[:, 3], np.ones(len(b))])
    p = uv1 @ np.linalg.inv(ground_homography(K, R, t)).T
    with np.errstate(divide="ignore", invalid="ignore"):
        xy = p[:, :2] / p[:, 2:3]
    xy[p[:, 2] <= 0] = np.nan                     # above the horizon: behind the camera on the ground
    return xy


def ground_to_texel(xy, res_m: float, extent) -> np.ndarray:
    """``[N, 2]`` texel ``(col, row)`` of ground ``(x, y)``; inverse of texel_to_ground."""
    x_min, _x_max, _y_min, y_max = extent
    xy = np.asarray(xy, np.float64).reshape(-1, 2)
    return np.column_stack([(xy[:, 0] - x_min) / res_m - 0.5, (y_max - xy[:, 1]) / res_m - 0.5])


def disc_kernel(radius_m: float, res_m: float) -> np.ndarray:
    """``[2r+1, 2r+1]`` bool disc of ``radius_m`` in texels, centred."""
    r = max(0, int(np.ceil(radius_m / res_m)))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy) * res_m * res_m <= radius_m * radius_m


def stamp(shape, centres_px, kernel) -> np.ndarray:
    """``[H, W]`` bool: ``kernel`` (odd-sized, centred) OR-ed at every texel
    ``(col, row)`` in ``centres_px``; NaN centres are skipped. Row offsets
    follow the texture (row down = -y)."""
    m = np.zeros(shape[:2], bool)
    kernel = np.asarray(kernel, bool)
    kh, kw = kernel.shape
    ay, ax = kh // 2, kw // 2
    h, w = shape[:2]
    for c, r in np.asarray(centres_px, np.float64).reshape(-1, 2):
        if not (np.isfinite(c) and np.isfinite(r)):
            continue
        r0, c0 = int(round(r)) - ay, int(round(c)) - ax
        ra, rb, ca, cb = max(0, r0), min(h, r0 + kh), max(0, c0), min(w, c0 + kw)
        if rb > ra and cb > ca:
            m[ra:rb, ca:cb] |= kernel[ra - r0:rb - r0, ca - c0:cb - c0]
    return m


def _luma16(bgr) -> np.ndarray:
    """uint16 luma x 256 of uint8 BGR (Rec. 601), 0..65280."""
    bgr = np.asarray(bgr)
    b, g, r = _LUMA_BGR
    return (bgr[..., 0].astype(np.uint16) * b + bgr[..., 1].astype(np.uint16) * g
            + bgr[..., 2].astype(np.uint16) * r)


def _rows_per_chunk(n: int, w: int, bytes_per_sample: int) -> int:
    return max(1, int(MAX_STACK_BYTES // max(1, n * w * bytes_per_sample)))


def _warp_frame_lens(img, M, K, k1: float, k2: float, size, min_px2: float, boxes):
    """:func:`warp_frame` through a radial lens: texel -> pinhole pixel by ``M``,
    -> film pixel by utils.lens.distort_pixels, sampled with cv2.remap. A texel
    past the lens's fold-over radius, behind the camera or off the film is not
    valid; the foreshortening test counts the lens's own area change
    (det of the radial Jacobian, ``s (s + 2 (k1 + 2 k2 r^2) r^2)``)."""
    import cv2

    from nfl_gsplat.utils.lens import distort_pixels

    w, h = size
    K = np.asarray(K, np.float64)
    cols, rows = np.meshgrid(np.arange(w, dtype=np.float64), np.arange(h, dtype=np.float64))
    p = np.stack([cols, rows, np.ones_like(cols)], axis=-1) @ M.T             # [H, W, 3]
    wgt = p[..., 2]
    front = wgt > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        uv_pin = np.where(front[..., None], p[..., :2] / wgt[..., None], np.nan)
        px2_pin = np.abs(np.linalg.det(M)) / np.abs(wgt) ** 3              # pinhole image area per texel
    x = (uv_pin[..., 0] - K[0, 2]) / K[0, 0]
    y = (uv_pin[..., 1] - K[1, 2]) / K[1, 1]
    r2 = x * x + y * y
    s = 1.0 + k1 * r2 + k2 * r2 * r2
    px2 = px2_pin * np.abs(s * (s + 2.0 * (k1 + 2.0 * k2 * r2) * r2))
    uv = distort_pixels(uv_pin, K, k1, k2)                                   # NaN past the fold-over
    ih, iw = img.shape[:2]
    u, v = uv[..., 0], uv[..., 1]
    with np.errstate(invalid="ignore"):
        valid = (front & np.isfinite(u) & np.isfinite(v) & (u >= 0) & (u <= iw - 1) & (v >= 0)
                 & (v <= ih - 1) & (px2 >= min_px2))
    map_x = np.where(np.isfinite(u), u, -1.0).astype(np.float32)
    map_y = np.where(np.isfinite(v), v, -1.0).astype(np.float32)
    warped = cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    if boxes is not None and len(boxes):
        free = (~people_mask(img.shape, boxes)).astype(np.uint8)
        free_w = cv2.remap(free, map_x, map_y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT,
                           borderValue=0)
        valid &= free_w.astype(bool)
    return warped, valid


def median_texture(frames, *, min_count: int = MIN_COUNT):
    """``(median [H, W, 3] uint8, count [H, W] int)`` over ``(texture, valid)``
    pairs: the plain per-channel median. Kept as the reference the robust
    estimate (``shorth_texture``, which the pipeline uses) is measured
    against; it drifts toward one-sided outliers and fails past 50 %."""
    textures = np.stack([f[0] for f in frames]).astype(np.uint8)          # [N, H, W, 3]
    valid = np.stack([f[1] for f in frames])                              # [N, H, W]
    count = valid.sum(axis=0)
    n, h, w, _ = textures.shape
    out = np.zeros((h, w, 3), np.uint8)
    rows_per_chunk = _rows_per_chunk(n, w, 3 * 4)
    for r0 in range(0, h, rows_per_chunk):
        r1 = min(h, r0 + rows_per_chunk)
        block = textures[:, r0:r1].astype(np.float32)
        block[~valid[:, r0:r1]] = np.nan
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)              # all-NaN texels
            med = np.nanmedian(block, axis=0)
        med[~np.isfinite(med)] = 0
        out[r0:r1] = np.clip(np.rint(med), 0, 255).astype(np.uint8)
    out[count < min_count] = 0
    return out, count


def _shorth_block(tex, ok):
    """Shortest-half estimate of one block: ``tex [N, P, 3]`` uint8, ``ok
    [N, P]`` bool -> ``(out [P, 3] uint8, count [P])``."""
    n, p = ok.shape
    lum = _luma16(tex)                                             # [N, P]
    lum[~ok] = _INVALID                                            # invalid sorts last
    lum_t = np.ascontiguousarray(lum.T)                            # [P, N]
    # uint16 + stable -> numpy's radix sort, O(N) per texel.
    order = np.argsort(lum_t, axis=1, kind="stable")
    sl = np.take_along_axis(lum_t, order, axis=1).astype(np.int32)
    count = ok.sum(axis=0)
    out = np.zeros((p, 3), np.uint8)
    by = np.argsort(count, kind="stable")
    cuts = np.flatnonzero(np.diff(count[by])) + 1
    for grp in np.split(by, cuts):
        c = int(count[grp[0]])
        if c == 0:
            continue
        h = c // 2 + 1                                             # Rousseeuw's h = [n/2] + 1
        L = sl[grp, :c]
        width = L[:, h - 1:] - L[:, :c - h + 1]                    # [G, c - h + 1]
        j = width.argmin(axis=1)
        win = j[:, None] + np.arange(h)                            # [G, h] sorted positions
        fidx = np.take_along_axis(order[grp], win, axis=1)         # [G, h] frame indices
        cols = tex[fidx, grp[:, None]]                             # [G, h, 3]
        # Per-channel median of the window: the colours come from the frames
        # whose luminance agrees, not from a different frame per channel.
        out[grp] = np.clip(np.rint(np.median(cols, axis=1)), 0, 255).astype(np.uint8)
    return out, count


def shorth_texture(frames, *, min_count: int = MIN_COUNT, masks=None):
    """``(estimate [H, W, 3] uint8, count [H, W] int)`` over ``(texture,
    valid)`` pairs: per texel, the samples sorted by luminance, the window of
    ``h = c // 2 + 1`` consecutive ones with the smallest luminance range
    (the shortest half, Rousseeuw 1984's LMS location), and the per-channel
    median of that window. Up to half the samples may be anything (a body,
    a shadow, a missed box) without moving it; the plain median is already
    pulled toward them at 10-40 %. ``masks`` (one ``[H, W]`` bool per frame)
    replaces the frames' own valid masks."""
    n = len(frames)
    if n == 0:
        raise ValueError("shorth_texture needs at least one frame")
    h, w = np.asarray(frames[0][1]).shape
    masks = [f[1] for f in frames] if masks is None else masks
    out = np.zeros((h, w, 3), np.uint8)
    count = np.zeros((h, w), np.int32)
    # Per (texel, frame): 3 colour + 1 mask + 2 + 2 luma + 8 order + 4 sorted + slack.
    rows = _rows_per_chunk(n, w, 24)
    for r0 in range(0, h, rows):
        r1 = min(h, r0 + rows)
        tex = np.stack([np.asarray(f[0])[r0:r1] for f in frames]).reshape(n, -1, 3)
        ok = np.stack([np.asarray(m)[r0:r1] for m in masks]).reshape(n, -1)
        o, c = _shorth_block(tex, ok)
        out[r0:r1] = o.reshape(r1 - r0, w, 3)
        count[r0:r1] = c.reshape(r1 - r0, w)
    out[count < min_count] = 0
    return out, count


def footprint_masks(frames, feet_px, kernel):
    """Per frame, ``valid`` minus ``kernel`` stamped at each foot texel."""
    return [np.asarray(v) & ~stamp(np.asarray(v).shape, fp, kernel) for (_t, v), fp in zip(frames, feet_px)]


def _frame_ratio(lum_f, lum_e, ok):
    """Robust frame/estimate luminance ratio over ``ok`` texels (every 3rd), or 1."""
    sel = ok.ravel()[::3]
    if sel.sum() < 500:
        return 1.0
    r = lum_f.ravel()[::3][sel] / lum_e.ravel()[::3][sel]
    return float(np.median(r))


def shadow_darkening(frames, feet_px, estimate, count, *, res_m: float, min_count: int = MIN_COUNT,
                     window_m: float = SHADOW_WINDOW_M, min_samples: int = SHADOW_MIN_SAMPLES):
    """``[k, k]`` float32 mean darkening ``1 - frame / estimate`` (luminance)
    around the feet, centred on the foot texel, NaN where fewer than
    ``min_samples`` (frame, foot) pairs saw that offset. Each frame's
    ratio is first divided by its median over the whole frame, so an
    exposure difference between cameras is not read as a shadow. Only
    texels valid in the frame (outside every box) and seen by the estimate
    count; the person's own box is therefore never in it."""
    half = max(1, int(round(window_m / 2.0 / res_m)))
    k = 2 * half + 1
    acc = np.zeros((k, k), np.float64)
    cnt = np.zeros((k, k), np.int64)
    lum_e = _luma16(estimate).astype(np.float32)
    seen = (np.asarray(count) >= min_count) & (lum_e >= 10 * 256)        # no division by near-black
    h, w = seen.shape
    for (tex, valid), fp in zip(frames, feet_px):
        fp = np.asarray(fp, np.float64).reshape(-1, 2)
        fp = fp[np.isfinite(fp).all(axis=1)]
        if not len(fp):
            continue
        lum_f = _luma16(tex).astype(np.float32)
        ok = np.asarray(valid) & seen
        g = _frame_ratio(lum_f, lum_e, ok)
        for c, r in fp:
            r0, c0 = int(round(r)) - half, int(round(c)) - half
            ra, rb, ca, cb = max(0, r0), min(h, r0 + k), max(0, c0), min(w, c0 + k)
            if rb <= ra or cb <= ca:
                continue
            m = ok[ra:rb, ca:cb]
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = lum_f[ra:rb, ca:cb] / (lum_e[ra:rb, ca:cb] * g)
            sl = (slice(ra - r0, rb - r0), slice(ca - c0, cb - c0))
            acc[sl] += np.where(m, np.clip(ratio, 0.0, 2.0), 0.0)
            cnt[sl] += m
    with np.errstate(invalid="ignore", divide="ignore"):
        dark = 1.0 - acc / cnt
    dark[cnt < min_samples] = np.nan
    return dark.astype(np.float32)


def shadow_template(darkening, *, res_m: float, threshold: float = SHADOW_DARKEN,
                    radius_m: float = SHADOW_RADIUS_M) -> np.ndarray:
    """``[k, k]`` bool: offsets darker than ``threshold`` that connect to the
    foot (through the ``radius_m`` disc), so speckle far out is not masked.
    Not grown; ``estimate_ground`` adds ``SHADOW_MARGIN_M`` when it stamps."""
    import cv2

    d = np.nan_to_num(np.asarray(darkening, np.float64), nan=0.0)
    k = d.shape[0]
    disc = np.zeros((k, k), bool)
    dk = disc_kernel(min(radius_m, (k // 2) * res_m), res_m)
    o = k // 2 - dk.shape[0] // 2
    disc[o:o + dk.shape[0], o:o + dk.shape[1]] = dk
    cand = (d > threshold) | disc
    _n, lab = cv2.connectedComponents(cand.astype(np.uint8), connectivity=8)
    keep = np.unique(lab[disc & cand])
    keep = keep[keep > 0]
    return np.isin(lab, keep) & (d > threshold)


def shadow_azimuths(darkening, template, *, res_m: float, inner_m: float = 0.75,
                    bin_deg: float = 5.0, min_rel: float = 0.3, min_sep_deg: float = 30.0):
    """``(azimuths_deg, lengths_m)`` of the shadow lobes: the peaks of the
    darkening summed by direction over template texels beyond ``inner_m``
    (inside, every bank's shadow overlaps and says nothing of direction).
    Azimuth is in the field frame, from +x toward +y (counter-clockwise
    seen from above); the light that throws a lobe is 180 deg opposite and
    ``atan(player height / length)`` above the ground. Length is the
    farthest template texel within one bin of the peak."""
    d = np.nan_to_num(np.asarray(darkening, np.float64), nan=0.0)
    t = np.asarray(template, bool)
    k = d.shape[0]
    half = k // 2
    rr, cc = np.mgrid[-half:half + 1, -half:half + 1]
    dx, dy = cc * res_m, -rr * res_m                                     # rows go down: -y
    rad = np.hypot(dx, dy)
    az = np.degrees(np.arctan2(dy, dx)) % 360.0
    use = t & (rad >= inner_m)
    nb = int(round(360.0 / bin_deg))
    if not use.any():
        return np.zeros(0), np.zeros(0)
    hist = np.bincount((az[use] / bin_deg).astype(int) % nb, weights=d[use] * rad[use], minlength=nb)
    sm = (np.roll(hist, 1) + 2 * hist + np.roll(hist, -1)) / 4.0          # circular smoothing
    peaks = [i for i in range(nb) if sm[i] > 0 and sm[i] >= sm[i - 1] and sm[i] > sm[(i + 1) % nb]
             and sm[i] >= min_rel * sm.max()]
    peaks.sort(key=lambda i: -sm[i])
    chosen: list[int] = []
    for i in peaks:
        if all(min(abs(i - j), nb - abs(i - j)) * bin_deg >= min_sep_deg for j in chosen):
            chosen.append(i)
    azs, lens = [], []
    for i in chosen:
        a = (i + 0.5) * bin_deg
        near = use & (np.abs((az - a + 180.0) % 360.0 - 180.0) <= bin_deg)
        azs.append(a)
        lens.append(float(rad[near].max()) if near.any() else 0.0)
    return np.asarray(azs), np.asarray(lens)


def frame_gains(frames, masks, estimate, count, *, min_count: int = MIN_COUNT,
                clamp=GAIN_RANGE, min_samples: int = 1000) -> np.ndarray:
    """``[N, 3]`` per-frame, per-channel gains that bring each frame to the
    estimate: the median of ``estimate / frame`` over texels both saw
    (every 3rd), clamped to ``clamp``; 1 where too few texels overlap.
    The robust, reference-based form of Brown & Lowe's (2007) gain
    compensation: each frame against the consensus instead of every pair."""
    est = np.asarray(estimate, np.float32)
    seen = np.asarray(count) >= min_count
    gains = np.ones((len(frames), 3), np.float32)
    for i, ((tex, _v), m) in enumerate(zip(frames, masks)):
        ok = (np.asarray(m) & seen).ravel()[::3]
        if ok.sum() < min_samples:
            continue
        f = np.asarray(tex, np.float32).reshape(-1, 3)[::3][ok]
        e = est.reshape(-1, 3)[::3][ok]
        for ch in range(3):
            good = (f[:, ch] >= 20) & (e[:, ch] >= 20)                    # off the black floor
            if good.sum() >= min_samples:
                gains[i, ch] = float(np.clip(np.median(e[good, ch] / f[good, ch]), *clamp))
    return gains


def apply_gains(frames, gains):
    """Frames with each texture scaled by its ``[3]`` gain (BGR), clipped to uint8."""
    out = []
    for (tex, valid), g in zip(frames, gains):
        if np.allclose(g, 1.0):
            out.append((tex, valid))
            continue
        scaled = np.clip(np.rint(np.asarray(tex, np.float32) * np.asarray(g, np.float32)), 0, 255)
        out.append((scaled.astype(np.uint8), valid))
    return out


@dataclass
class GroundEstimate:
    """The robust ground texture and what was learned on the way."""

    texture: np.ndarray                       # [H, W, 3] uint8 BGR, 0 where count < min_count
    count: np.ndarray                         # [H, W] frames that saw each texel (after masking)
    footprint: np.ndarray                     # [k, k] bool kernel stamped at every foot
    shadow_darkening: np.ndarray | None = None  # [k', k'] float32 mean darkening around a foot
    shadow_template: np.ndarray | None = None   # [k', k'] bool measured lobes (before the disc)
    shadow_azimuths_deg: np.ndarray = field(default_factory=lambda: np.zeros(0))
    shadow_lengths_m: np.ndarray = field(default_factory=lambda: np.zeros(0))
    gains: np.ndarray | None = None           # [N, 3] per-frame BGR gains when compensated
    n_frames: int = 0


def estimate_ground(frames, feet, *, res_m: float, extent=None, min_count: int = MIN_COUNT,
                    shadow_radius_m: float = SHADOW_RADIUS_M, shadow_template_on: bool = True,
                    gain_compensate: bool = False, window_m: float = SHADOW_WINDOW_M,
                    darken: float = SHADOW_DARKEN) -> GroundEstimate:
    """The ground texture from warped ``frames`` (``(texture, valid)``,
    ``valid`` already without the person boxes) and ``feet`` (per frame,
    ``[k, 2]`` ground ``(x, y)`` of every box's foot point).

    Pass 1: shortest-half estimate with a ``shadow_radius_m`` disc around
    every foot masked. Then, optionally, per-frame gains against it, and
    the shadow template measured against it; pass 2 with the disc and the
    template stamped at every foot."""
    extent = texture_extent() if extent is None else extent
    if len(frames) != len(feet):
        raise ValueError(f"{len(frames)} frames but {len(feet)} foot lists")
    feet_px = [ground_to_texel(f, res_m, extent) if len(f) else np.zeros((0, 2)) for f in feet]
    disc = disc_kernel(shadow_radius_m, res_m) if shadow_radius_m > 0 else np.zeros((1, 1), bool)
    has_feet = any(len(f) for f in feet_px)
    masks = footprint_masks(frames, feet_px, disc) if has_feet and shadow_radius_m > 0 else None
    est, count = shorth_texture(frames, min_count=min_count, masks=masks)
    result = GroundEstimate(texture=est, count=count, footprint=disc, n_frames=len(frames))
    again = False
    if gain_compensate:
        gains = frame_gains(frames, masks if masks is not None else [f[1] for f in frames], est, count,
                            min_count=min_count)
        frames = apply_gains(frames, gains)
        result.gains = gains
        again = True
    kernel = disc
    if shadow_template_on and has_feet:
        dark = shadow_darkening(frames, feet_px, est, count, res_m=res_m, min_count=min_count,
                                window_m=window_m)
        tmpl = shadow_template(dark, res_m=res_m, threshold=darken, radius_m=shadow_radius_m)
        result.shadow_darkening, result.shadow_template = dark, tmpl
        result.shadow_azimuths_deg, result.shadow_lengths_m = shadow_azimuths(dark, tmpl, res_m=res_m)
        frac = float(tmpl.mean())
        if frac > 0.5:
            _LOG.warning("shadow template covers %.0f%% of its %.0f m window: the darkening is not "
                         "local to the feet (exposure drift?); try --gain-compensate or "
                         "--no-shadow-template", 100 * frac, window_m)
        if tmpl.any():
            kernel = _union_centred(disc, _grow(tmpl, SHADOW_MARGIN_M, res_m))
            again = True
    if again:
        masks = footprint_masks(frames, feet_px, kernel) if has_feet and kernel.any() else None
        est, count = shorth_texture(frames, min_count=min_count, masks=masks)
        result.texture, result.count, result.footprint = est, count, kernel
    return result


def _grow(mask, margin_m: float, res_m: float) -> np.ndarray:
    """``mask`` dilated by a ``margin_m`` disc (at least one texel), same shape."""
    import cv2

    k = disc_kernel(max(margin_m, res_m), res_m).astype(np.uint8)
    return cv2.dilate(np.asarray(mask, np.uint8), k) > 0


def _union_centred(a, b) -> np.ndarray:
    """OR of two odd-sized centred bool kernels, on the larger grid."""
    k = max(a.shape[0], b.shape[0])
    out = np.zeros((k, k), bool)
    for m in (a, b):
        o = (k - m.shape[0]) // 2
        out[o:o + m.shape[0], o:o + m.shape[1]] |= m
    return out


def footage_colours(footage, count, *, min_count: int = MIN_COUNT):
    """``(turf, paint)`` of the footage, uint8 triples in the texture's own
    channel order (BGR from footage_texture): the median
    of the seen texels is turf; the paint is the median of the brightest
    2 % (lines and numerals). The procedural remainder of a composite is
    drawn in these so the seam is a change of detail, not of colour."""
    seen = np.asarray(footage)[np.asarray(count) >= min_count].astype(np.float32)
    if len(seen) < 100:
        return None, None
    lum = seen.mean(axis=1)
    turf = np.median(seen[lum <= np.percentile(lum, 90)], axis=0)
    bright = seen[lum >= np.percentile(lum, 98)]
    paint = np.median(bright, axis=0) if len(bright) >= 20 else np.array([240.0, 240.0, 240.0])
    return tuple(int(round(v)) for v in turf), tuple(int(round(v)) for v in paint)


def paint_coverage(res_m: float, shape=None) -> np.ndarray:
    """``[H, W]`` float32 in 0..1: where the regulation layout has paint
    (lines, hashes, numerals), from procedural_field drawn white on black.
    The one place that knows how; swap for a procedural_field function
    should it grow one."""
    from nfl_gsplat.field.procedural_field import render_field_texture

    img = render_field_texture(res_m, turf_rgb=(0, 0, 0), paint_rgb=(255, 255, 255), mow_stripes=False)
    cov = img[..., 0].astype(np.float32) / 255.0
    if shape is not None and cov.shape != tuple(shape[:2]):
        from nfl_gsplat.errors import SetupError

        raise SetupError(f"paint layout at {res_m} m is {cov.shape}, the texture {tuple(shape[:2])}: "
                         "the footage texture must use procedural_field's default extent")
    return cov


def hole_mask(count, *, res_m: float, min_count: int = MIN_COUNT, fill_max_m: float = FILL_MAX_M):
    """``[H, W]`` bool: unseen texels inside the morphological closing of the
    seen ones by a ``fill_max_m`` disc (gaps narrower than twice it, holes
    and notches), so the footage is not extended outward past its edge."""
    import cv2

    seen = np.asarray(count) >= min_count
    if fill_max_m <= 0 or not seen.any():
        return np.zeros_like(seen)
    r = fill_max_m / res_m
    d_out = cv2.distanceTransform((~seen).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    dil = d_out <= r
    d_in = cv2.distanceTransform(dil.astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return (d_in > r) & ~seen


def fill_holes(footage, count, *, res_m: float, min_count: int = MIN_COUNT,
               fill_max_m: float = FILL_MAX_M, paint_bgr=None, coverage=None, min_support: float = 0.15):
    """``(texture, filled)``: the footage with its holes (``hole_mask``)
    filled from the neighbouring turf, ``filled`` [H, W] bool where it did.

    The turf comes by normalised convolution (Knutsson & Westin 1993),
    ``blur(img * c) / blur(c)`` with certainty ``c`` = seen and not paint,
    at the smallest of four scales up to ``fill_max_m`` whose ``blur(c)``
    reaches ``min_support``: the local turf level, mowing band included,
    with no paint smeared in. The regulation paint (``paint_coverage``) is
    then drawn over it in ``paint_bgr`` (the footage's, from
    footage_colours, when None), so the lines run through the hole."""
    import cv2

    footage = np.asarray(footage)
    holes = hole_mask(count, res_m=res_m, min_count=min_count, fill_max_m=fill_max_m)
    out = footage.copy()
    if not holes.any():
        return out, holes
    seen = np.asarray(count) >= min_count
    cov = paint_coverage(res_m, footage.shape) if coverage is None else np.asarray(coverage, np.float32)
    grow = max(1, int(round(0.5 / res_m)))                     # footage paint is blurred by calibration
    near_paint = cv2.dilate((cov > 0.05).astype(np.uint8), np.ones((2 * grow + 1,) * 2, np.uint8)) > 0
    cert = (seen & ~near_paint).astype(np.float32)
    img = footage.astype(np.float32) * cert[..., None]
    fill = np.zeros(footage.shape, np.float32)
    todo = holes.copy()
    for s_m in (fill_max_m / 8, fill_max_m / 4, fill_max_m / 2, fill_max_m):
        if not todo.any():
            break
        s = max(0.5, s_m / res_m)
        den = cv2.GaussianBlur(cert, (0, 0), s)
        num = cv2.GaussianBlur(img, (0, 0), s)
        ok = todo & (den >= min_support)
        fill[ok] = num[ok] / den[ok, None]
        todo &= ~ok
    filled = holes & ~todo
    if paint_bgr is None:
        _turf, paint_bgr = footage_colours(footage, count, min_count=min_count)
    if paint_bgr is not None:
        a = cov[..., None]
        fill = fill * (1.0 - a) + np.asarray(paint_bgr, np.float32) * a
    out[filled] = np.clip(np.rint(fill[filled]), 0, 255).astype(np.uint8)
    return out, filled


def composite(procedural, footage, count, *, min_count: int = MIN_COUNT,
              feather_px: int = FEATHER_PX, filled=None) -> np.ndarray:
    """Footage where enough frames saw the ground (or ``filled`` says it was
    filled from them), procedural elsewhere, feathered at the edge."""
    import cv2

    alpha = (np.asarray(count) >= min_count)
    if filled is not None:
        alpha = alpha | np.asarray(filled, bool)
    alpha = alpha.astype(np.float32)
    # The estimate is noisy texel to texel and the splatter draws each texel
    # as a dot; a one-texel blur reads as turf instead of a grid.
    footage = cv2.GaussianBlur(np.asarray(footage, np.float32), (3, 3), 0)
    if feather_px > 0:
        k = 2 * feather_px + 1
        eroded = cv2.erode(alpha, np.ones((k, k), np.uint8))
        alpha = cv2.GaussianBlur(eroded, (k, k), 0)
    a = alpha[..., None]
    out = a * np.asarray(footage, np.float32) + (1 - a) * np.asarray(procedural, np.float32)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def sampled_frames(video, n: int, stride: int, keep=None):
    """``(frame, bgr)`` for every ``stride``-th frame below ``n`` that
    ``keep(frame)`` accepts, decoding the video once from the start:
    ``grab()`` steps over the others without converting them. Seeking
    (``CAP_PROP_POS_FRAMES``) re-decodes from the previous keyframe on
    every call and can land on the wrong frame in streams with B-frames."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        from nfl_gsplat.errors import SetupError

        raise SetupError(f"cannot open {video}; check the path and that OpenCV has an FFmpeg backend")
    try:
        for f in range(n):
            if f % stride or (keep is not None and not keep(f)):
                if not cap.grab():
                    return
                continue
            ok, bgr = cap.read()
            if not ok:
                return
            yield f, bgr
    finally:
        cap.release()


def footage_ground(videos, tracks, *, res_m: float, stride: int = 4, extent=None,
                   min_px2: float = MIN_PX2, min_count: int = MIN_COUNT, boxes=None,
                   shadow_radius_m: float = SHADOW_RADIUS_M, shadow_template_on: bool = True,
                   gain_compensate: bool = False, prefilter: bool = False) -> GroundEstimate:
    """The robust ground texture over the play from ``{cam: video_path}`` and
    ``{cam: CameraTrack}``; ``boxes[cam][frame]`` (person boxes, pixels, the
    video's own frame index as in tracks.parquet) are masked out and their
    foot points carry the shadow footprint. The texture is BGR like
    procedural_field's, so the two composite and render alike."""
    import cv2

    extent = texture_extent() if extent is None else extent
    frames, feet = [], []
    for cam, video in videos.items():
        tr = tracks[cam]
        cap = cv2.VideoCapture(str(video))
        n_video = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        n = min(n_video, tr.num_frames)
        used = 0
        for f, bgr in sampled_frames(video, n, stride, keep=lambda f, tr=tr: tr.conf[f] > 0):
            intr, pose = tr.at(f)
            K = np.array([[intr.fx, 0, intr.cx], [0, intr.fy, intr.cy], [0, 0, 1.0]])
            # BGR, as procedural_field's texture: texture_to_gaussians flips once.
            bx = boxes.get(cam, {}).get(f) if boxes else None
            frames.append(warp_frame(bgr, K, pose.R, pose.t, res_m=res_m, extent=extent,
                                     min_px2=min_px2, boxes=bx, prefilter=prefilter, dist=tr.distortion(f)))
            has_bx = bx is not None and len(bx)
            feet.append(foot_points(bx, K, pose.R, pose.t) if has_bx else np.zeros((0, 2)))
            used += 1
        _LOG.info("footage texture: %s, %d frames warped (stride %d)", cam, used, stride)
    if not frames:
        from nfl_gsplat.errors import SetupError

        raise SetupError("no frames with a calibrated camera; check cameras.npz conf")
    return estimate_ground(frames, feet, res_m=res_m, extent=extent, min_count=min_count,
                           shadow_radius_m=shadow_radius_m, shadow_template_on=shadow_template_on,
                           gain_compensate=gain_compensate)


def footage_texture(videos, tracks, *, res_m: float, stride: int = 4, extent=None,
                    min_px2: float = MIN_PX2, min_count: int = MIN_COUNT, boxes=None, **kw):
    """``(texture, count)`` of ``footage_ground`` (keyword options pass through)."""
    g = footage_ground(videos, tracks, res_m=res_m, stride=stride, extent=extent, min_px2=min_px2,
                       min_count=min_count, boxes=boxes, **kw)
    return g.texture, g.count


def save_texture(path: Path | str, texture, count, *, res_m: float, filled=None, extras=None) -> Path:
    """``texture``, ``count``, ``res_m`` and, when given, ``filled`` and the
    ``extras`` arrays (shadow template, azimuths, gains) in one npz."""
    path = Path(path)
    arrays = dict(texture=np.asarray(texture, np.uint8), count=np.asarray(count, np.int32),
                  res_m=np.array(float(res_m)))
    if filled is not None:
        arrays["filled"] = np.asarray(filled, bool)
    for k, v in (extras or {}).items():
        if v is not None:
            arrays[k] = np.asarray(v)
    atomic_npz(path, compressed=True, **arrays)
    return path


def load_texture(path: Path | str):
    """``(texture uint8 [H, W, 3], res_m)``."""
    z = np.load(Path(path))
    return z["texture"], float(z["res_m"])
