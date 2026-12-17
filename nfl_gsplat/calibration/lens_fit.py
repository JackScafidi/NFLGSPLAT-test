"""Estimate a clip's radial lens distortion from the painted yard lines.

WHY. ``utils.lens`` gives every camera a lens; this measures it. Without a lens
the camera solve fits a pinhole to bent lines and puts the bend into rotation
and focal length (review R16, V09).

METHOD: plumb lines. "A camera follows the pinhole model if and only if the
projection of every line in space onto the camera is a line" (Devernay and
Faugeras, Machine Vision and Applications 2001,
https://doi.org/10.1007/PL00013269). Each 5-yard line is straight on the field,
so after removing the right distortion the paint sampled along one yard line in
one frame is collinear. The cost asks nothing of the camera's pose or zoom: a
straight-line residual is unchanged by any homography, so k1 cannot trade
against rotation and focal length the way it does in a reprojection fit (the
failure TVCalib reports at narrow fields of view, arXiv 2207.11709 App. D). The
pinhole camera is then re-solved on undistorted paint (refine_paint).

PARAMETERS. The lens is fitted in pixel-normalised units (r in half-diagonals,
``utils.lens.LensModel``): k1 = lam (f / h)^2 and x_n = r_px / f, so the bend
lam (r_px / h)^2 does not depend on the focal length at all, and the fit is
blind to an error in the solve's zoom. ``zoom=True`` adds a slope in ln f for a
lens whose barrel fades as it zooms in (consumer zoom lenses: "K1 decreases
monotonically with increasing zoom", Al-Ajlouni and Fraser, ISPRS 2006); it is
only identifiable when the clip spans a real zoom range.

MEASUREMENT. Sub-pixel points on the paint, not the line detector's segments:
``detect_lines`` merges a yard line into one segment, two endpoints, which
carry no bend. For each 5-yard line the pinhole camera projects, the image is
sampled across the line at many points and the white ridge's centre found to
a fraction of a pixel; players' boxes are skipped.

ACCEPTANCE. The repo's rule that a correction must beat what it corrects: the
fit is applied only if the lens terms explain the paint far better than chance,
move the frame's corner by a few pixels at least, straighten the paint and stay
off their bounds (:func:`accept`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from nfl_gsplat.calibration.field_landmarks import (GOAL_LINE_X_M, HALF_WIDTH_M,
                                                    YARD_LINE_SPACING_M)
from nfl_gsplat.utils.lens import LensModel, max_valid_r2, undistort_pixels

# A fit is applied only if (see accept): the lens terms beat the residual noise by
# this F statistic, move the image corner this many pixels, and lower the paint's
# p90 distance from straight by this fraction.
MIN_F: float = 25.0
MIN_CORNER_PX: float = 2.0
MIN_GAIN_FRAC: float = 0.10
OUTLIER_PX: float = 3.0
# |lam1| is the pixel shift at the image corner as a fraction of the half
# diagonal. 0.25 is 275 px at 1080p, far beyond a broadcast lens; a fit at
# the bound is the optimiser running away, and is refused.
MAX_ABS_LAM: float = 0.25
MAX_ABS_SLOPE: float = 0.25
# Sampling the paint across each projected yard line.
SAMPLES_PER_LINE: int = 48
GATE_PX: float = 30.0           # how far across the pinhole line the bent paint may be
PROFILE_STEP_PX: float = 0.5
RIDGE_HALF_PX: float = 4.0      # matched-filter half-width: the paint is a ridge narrower than this
MIN_CONTRAST: float = 18.0      # grey levels the ridge must stand above its sides
EDGE_MARGIN_PX: float = 4.0
MIN_GROUP_POINTS: int = 8
MIN_GROUP_SPAN_FRAC: float = 0.30   # of the image height: a short piece of a line shows no bend
SOFT_L1_PX: float = 1.0
CLUSTER_PX: float = 6.0         # across-line spread of one line's points under a pinhole (bend + noise)
STRAY_PX: float = 2.0           # a point this far off its line's smooth curve is not that line


@dataclass(frozen=True)
class LineGroup:
    """Recorded pixels ``[M, 2]`` on one straight world line in one frame, with that
    frame's ``K`` (only its principal point and focal length are used)."""
    points: np.ndarray
    K: np.ndarray


@dataclass(frozen=True)
class LensFit:
    lens: LensModel
    before_px: float        # p90 distance of a paint point from its line's best straight line, pinhole
    after_px: float         # the same after undistorting with the fitted lens
    n_groups: int
    n_points: int
    n_frames: int
    f_stat: float = 0.0     # how much better than chance the lens explains the paint (see accept)
    corner_px: float = 0.0  # how far the lens moves the image corner, px (at the clip's typical zoom)


def yard_line_world_segments(half_width_m: float = HALF_WIDTH_M) -> np.ndarray:
    """``[L, 2, 3]`` world endpoints of every 5-yard line between the goal lines (the
    goal lines included), sideline to sideline, z = 0."""
    n = int(round(2 * GOAL_LINE_X_M / YARD_LINE_SPACING_M))
    xs = -GOAL_LINE_X_M + YARD_LINE_SPACING_M * np.arange(0, n + 1)
    return np.array([[[x, -half_width_m, 0.0], [x, half_width_m, 0.0]] for x in xs])


def _bilinear(gray, xy):
    import cv2

    m = np.asarray(xy, np.float32)
    out = cv2.remap(gray, m[..., 0], m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                    borderValue=np.nan)
    return out


def _in_boxes(uv, boxes):
    if boxes is None or len(boxes) == 0:
        return np.zeros(len(uv), bool)
    b = np.asarray(boxes, float).reshape(-1, 4)
    u, v = uv[:, 0:1], uv[:, 1:2]
    return np.any((u >= b[:, 0]) & (u <= b[:, 2]) & (v >= b[:, 1]) & (v <= b[:, 3]), axis=1)


def sample_paint_lines(image_bgr, K, R, t, *, player_boxes=None, dist=None) -> list[LineGroup]:
    """The painted 5-yard lines as sub-pixel points, one :class:`LineGroup` per line.

    The camera (``K, R, t``, with ``dist`` if one is already known) says roughly where
    each yard line is; across it, a grey profile of +-GATE_PX is matched against a ridge
    RIDGE_HALF_PX wide, and the peak's centre is refined by a parabola. A peak lower than
    MIN_CONTRAST, at the gate, or inside a player's box is not paint."""
    from nfl_gsplat.utils.geometry import project_points

    img = np.asarray(image_bgr)
    gray = (img if img.ndim == 2 else img[..., :3] @ np.array([0.114, 0.587, 0.299])).astype(np.float32)
    hgt, wid = gray.shape[:2]
    offs = np.arange(-GATE_PX, GATE_PX + 1e-9, PROFILE_STEP_PX)
    k = int(round(RIDGE_HALF_PX / PROFILE_STEP_PX))
    out: list[LineGroup] = []
    for seg in yard_line_world_segments():
        a = np.linspace(0.0, 1.0, 400)[:, None]
        world = seg[0] * (1 - a) + seg[1] * a
        uv = project_points(world, np.asarray(K, float), np.asarray(R, float), np.asarray(t, float), dist)
        ok = np.isfinite(uv).all(1)
        ok &= (uv[:, 0] > GATE_PX) & (uv[:, 0] < wid - GATE_PX) & (uv[:, 1] > GATE_PX) & (uv[:, 1] < hgt - GATE_PX)
        if ok.sum() < 4:
            continue
        uv_in = uv[ok]
        # evenly spaced along the visible part, by arc length
        arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(uv_in, axis=0), axis=1))])
        if arc[-1] < MIN_GROUP_SPAN_FRAC * hgt:
            continue
        s = np.linspace(arc[0], arc[-1], SAMPLES_PER_LINE)
        centres = np.stack([np.interp(s, arc, uv_in[:, 0]), np.interp(s, arc, uv_in[:, 1])], 1)
        tang = np.gradient(centres, axis=0)
        tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-12
        normal = np.stack([-tang[:, 1], tang[:, 0]], 1)
        pts = centres[:, None, :] + offs[None, :, None] * normal[:, None, :]          # [S, P, 2]
        prof = _bilinear(gray, pts).astype(np.float64)                               # [S, P]
        resp = np.full_like(prof, -np.inf)
        resp[:, k:-k] = prof[:, k:-k] - 0.5 * (prof[:, :-2 * k] + prof[:, 2 * k:])
        resp = np.where(np.isfinite(resp), resp, -np.inf)
        j = np.argmax(resp, axis=1)
        peak = resp[np.arange(len(j)), j]
        good = (peak >= MIN_CONTRAST) & (j > k) & (j < len(offs) - k - 1)
        # Centre of the ridge: the intensity centroid above the profile's local floor, over
        # a window the matched filter's peak marks. A parabola on the filter response is
        # biased once the paint is wider than the filter (a near yard line).
        win = np.arange(-2 * k, 2 * k + 1)
        idx = np.clip(j[:, None] + win[None, :], 0, len(offs) - 1)
        vals = np.take_along_axis(prof, idx, axis=1)
        floor = np.nanmin(vals, axis=1, keepdims=True)
        top = np.nanmax(vals, axis=1, keepdims=True)
        wgt = np.clip(vals - 0.5 * (floor + top), 0.0, None)
        wgt = np.where(np.isfinite(wgt), wgt, 0.0)
        wsum = wgt.sum(axis=1)
        good &= wsum > 0
        cen = np.where(wsum > 0, (wgt * idx).sum(axis=1) / np.where(wsum > 0, wsum, 1.0), j)
        off = cen * PROFILE_STEP_PX - GATE_PX
        found = centres + off[:, None] * normal
        good &= ~_in_boxes(found, player_boxes)
        good &= (found[:, 0] > EDGE_MARGIN_PX) & (found[:, 0] < wid - EDGE_MARGIN_PX)
        good &= (found[:, 1] > EDGE_MARGIN_PX) & (found[:, 1] < hgt - EDGE_MARGIN_PX)
        p = _drop_strays(found[good])
        if len(p) < MIN_GROUP_POINTS or np.ptp(p, axis=0).max() < MIN_GROUP_SPAN_FRAC * hgt:
            continue
        out.append(LineGroup(points=p, K=np.asarray(K, np.float64)))
    return out


def _drop_strays(p, *, tol_px: float = STRAY_PX, rounds: int = 3):
    """Points of one line that a smooth curve through the rest misses by more than
    ``tol_px`` (the neighbouring yard line, a hash mark, a numeral) are dropped. The
    curve is a quadratic in the line's own frame, so a real bend is kept."""
    if len(p) < MIN_GROUP_POINTS:
        return p
    # First the majority line: the gate can reach the next yard line where the lines
    # crowd together, and a least-squares curve would bridge the two. Points within
    # CLUSTER_PX (across the line) of the most crowded spot are the line.
    c = p.mean(axis=0)
    _, _, vt = np.linalg.svd(p - c, full_matrices=False)
    across = (p - c) @ vt[1]
    crowd = (np.abs(across[:, None] - across[None, :]) <= CLUSTER_PX).sum(axis=1)
    keep = np.abs(across - across[np.argmax(crowd)]) <= 2.0 * CLUSTER_PX
    for _ in range(rounds):
        if keep.sum() < MIN_GROUP_POINTS:
            break
        c = p[keep].mean(axis=0)
        _, _, vt = np.linalg.svd(p[keep] - c, full_matrices=False)
        along = (p - c) @ vt[0]
        across = (p - c) @ vt[1]
        coef = np.polyfit(along[keep], across[keep], 2)
        res = np.abs(across - np.polyval(coef, along))
        new = res <= max(tol_px, 3.0 * 1.4826 * np.median(res[keep]))
        if np.array_equal(new, keep):
            break
        keep = new
    return p[keep]


def _line_distances(xy):
    """Perpendicular distances of points ``[M, 2]`` to their total-least-squares line."""
    c = xy - xy.mean(axis=0)
    _, _, vt = np.linalg.svd(c, full_matrices=False)
    return c @ vt[-1]


def _lens_from(params, *, zoom: bool, k2: bool, f_ref: float, f_lo: float, f_hi: float) -> LensModel:
    lam1 = float(params[0])
    i = 1
    slope = 0.0
    lam2 = 0.0
    if zoom:
        slope = float(params[i])
        i += 1
    if k2:
        lam2 = float(params[i])
    return LensModel(lam1=lam1, lam2=lam2, f_ref=f_ref, slope=slope,
                     f_lo=f_lo if zoom else 0.0, f_hi=f_hi if zoom else float("inf"))


def _residuals_px(groups, lens: LensModel | None, width: int, height: int) -> np.ndarray:
    out = []
    for g in groups:
        if lens is None or lens.is_zero:
            xy = g.points
        else:
            k1, k2 = lens.k(float(g.K[0, 0]), width, height)
            xy = undistort_pixels(g.points, g.K, k1, k2)
        if not np.isfinite(xy).all():
            out.append(np.full(len(g.points), 1e3))       # a lens that folds the paint over is wrong
            continue
        out.append(_line_distances(xy))
    return np.concatenate(out) if out else np.zeros(0)


def fit_lens(groups: list[LineGroup], width: int, height: int, *, zoom: bool = False,
             k2: bool = False, n_frames: int = 0) -> LensFit:
    """The clip's :class:`LensModel` that makes every group straight (module doc). A
    soft-L1 loss keeps a stray point (a hash mark, a numeral's edge) from bending it."""
    groups = [g for g in groups if len(g.points) >= 3]
    if not groups:
        raise ValueError("fit_lens: no paint lines with 3 or more points")
    fs = np.array([float(g.K[0, 0]) for g in groups])
    f_ref = float(np.exp(np.median(np.log(fs))))
    f_lo, f_hi = float(fs.min()), float(fs.max())
    zoom = bool(zoom and f_hi / f_lo > 1.15)          # a slope needs a real zoom range to be seen

    def model(p):
        return _lens_from(p, zoom=zoom, k2=k2, f_ref=f_ref, f_lo=f_lo, f_hi=f_hi)

    lo = [-MAX_ABS_LAM] + ([-MAX_ABS_SLOPE] if zoom else []) + ([-MAX_ABS_LAM] if k2 else [])
    x0 = np.zeros(len(lo))
    sol = least_squares(lambda p: _residuals_px(groups, model(p), width, height), x0,
                        loss="soft_l1", f_scale=SOFT_L1_PX, bounds=(np.array(lo), -np.array(lo)),
                        x_scale=0.01, max_nfev=200)
    lens = model(sol.x)
    r0 = np.abs(_residuals_px(groups, None, width, height))
    r1 = np.abs(_residuals_px(groups, lens, width, height))
    # Outliers (a stray point the soft-L1 loss ignored) are left out of the test statistic,
    # judged under the fitted lens, the model the test asks about.
    inl = r1 <= OUTLIER_PX
    p = len(x0)
    dof = int(inl.sum()) - p - 2 * len(groups)          # each group also fits its own line
    sse0, sse1 = float(np.sum(r0[inl] ** 2)), float(np.sum(r1[inl] ** 2))
    f_stat = ((sse0 - sse1) / p) / (sse1 / dof) if dof > 0 and sse1 > 0 else float("inf")
    h = 0.5 * float(np.hypot(width, height))
    corner = abs(lens.lam_at(f_ref)) * h * (1 + abs(lens.lam_at(f_ref)))
    return LensFit(lens=lens, before_px=float(np.percentile(r0, 90)), after_px=float(np.percentile(r1, 90)),
                   n_groups=len(groups), n_points=int(r0.size), n_frames=int(n_frames),
                   f_stat=float(f_stat), corner_px=float(corner))


def accept(fit: LensFit) -> bool:
    """Apply the fit only when (1) it explains the paint far better than chance
    (F statistic of the lens terms against the residual noise >= MIN_F: a lens is
    one or two numbers against hundreds of paint points, and the bend lives on the
    few lines near the frame's edge, so a median residual hides it), (2) it moves
    the image corner by at least MIN_CORNER_PX (smaller is not worth a change to
    every camera), (3) the paint's p90 distance from straight drops by MIN_GAIN_FRAC,
    (4) every coefficient stays off its bound (a fit at a bound ran away), and (5) the
    lens does not fold over inside the frame at any focal length the clip used (a
    folded corner has no undistorted point, so every reader past it gets NaN)."""
    if not (np.isfinite(fit.before_px) and np.isfinite(fit.after_px)):
        return False
    if fit.f_stat < MIN_F or fit.corner_px < MIN_CORNER_PX:
        return False
    if fit.before_px - fit.after_px < MIN_GAIN_FRAC * fit.before_px:
        return False
    lm = fit.lens
    return (abs(lm.lam1) < 0.99 * MAX_ABS_LAM and abs(lm.lam2) < 0.99 * MAX_ABS_LAM
            and abs(lm.slope) < 0.99 * MAX_ABS_SLOPE and covers_frame(lm))


def covers_frame(lens: LensModel) -> bool:
    """True if the lens still maps some undistorted point onto the frame's corner at the
    clip's shortest, reference and longest focal length. In half-diagonal units the
    corner sits at distorted radius 1; the barrel map only reaches radius
    sqrt(s) (1 + lam1 s + lam2 s^2) before it folds over at s = max_valid_r2(lam1, lam2).
    With lam2 = 0 that rules out lam1 < -4/27."""
    fs = [lens.f_ref] + [f for f in (lens.f_lo, lens.f_hi) if 0.0 < f < math.inf]
    for f in fs:
        lam1 = lens.lam_at(f)
        s = max_valid_r2(lam1, lens.lam2)
        if math.isinf(s):
            continue
        if math.sqrt(s) * (1.0 + lam1 * s + lens.lam2 * s * s) <= 1.0:
            return False
    return True


def undistort_segments(segments, K, dist):
    """Detected YardLineSeg endpoints moved to where a pinhole camera with ``K`` sees them;
    segments whose endpoint the lens never records are dropped. Identity for None."""
    if dist is None or len(segments) == 0:
        return list(segments)
    from nfl_gsplat.calibration.field_features import YardLineSeg

    p = np.array([[s.p0[0], s.p0[1], s.p1[0], s.p1[1]] for s in segments], float).reshape(-1, 2)
    q = undistort_pixels(p, K, float(dist[0]), float(dist[1])).reshape(-1, 4)
    return [YardLineSeg((float(a), float(b)), (float(c), float(d)))
            for a, b, c, d in q if np.isfinite([a, b, c, d]).all()]
