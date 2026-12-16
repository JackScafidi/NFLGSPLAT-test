"""Radial lens distortion: the camera model every projection path shares.

WHY. Every camera in the pipeline was a pinhole. A broadcast zoom lens at the
wide end bends straight lines (barrel distortion), most at the frame's edges,
which is where the far sideline and the end of a long run are. A pinhole fitted
to bent lines puts the error into rotation and focal length, and the field
texture, the splat and every placed player inherit it (review R16, V09).

MODEL. Brown's radial terms on normalised image coordinates, the convention of
OpenCV (``cv2.projectPoints`` with ``distCoeffs = (k1, k2, 0, 0)``) and of
nerfstudio's ``OPENCV`` camera, so the numbers go to those tools unchanged::

    x = (u - cx) / fx,   r^2 = x^2 + y^2,   x_d = x * (1 + k1 r^2 + k2 r^4)

k1 only is what broadcast sports calibration uses (BroadTrack; the SoccerNet
"pinhole + k1" protocol), k2 is kept for the solve to try.

ZOOM. The lens zooms through the play and its distortion changes with focal
length, and a normalised k1 that bends the image's edge by the same number of
PIXELS grows with f^2. So a clip's lens is stored as :class:`LensModel`, a
coefficient ``lam`` in pixel-normalised units (r measured in half-diagonals of
the image), optionally linear in log focal length, and every frame's (k1, k2)
is derived from that frame's own fx. A stage that re-solves the zoom therefore
keeps the matching distortion without carrying a per-frame array.

FOLD-OVER. With barrel distortion (k1 < 0) the map r_u -> r_d stops increasing
at r_u^2 = -1 / (3 k1): a point far outside the image would come back INSIDE it.
:func:`distort_normalized` returns NaN past that radius and
:func:`undistort_normalized` past its image, so a point that is not seen is
never drawn.

Numpy only, like ``utils.geometry``: safe from every conda environment.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

Dist = tuple[float, float]          # (k1, k2)
NEWTON_ITERS: int = 12


def _is_zero(k1: float, k2: float) -> bool:
    return k1 == 0.0 and k2 == 0.0


def max_valid_r2(k1: float, k2: float = 0.0) -> float:
    """Largest undistorted r^2 for which r_d(r_u) = r_u (1 + k1 r^2 + k2 r^4) is still
    increasing (d r_d / d r_u = 1 + 3 k1 r^2 + 5 k2 r^4 > 0); ``inf`` if it always is."""
    # 5 k2 s^2 + 3 k1 s + 1 = 0 in s = r^2; the smallest positive root bounds the domain.
    if k2 == 0.0:
        return math.inf if k1 >= 0.0 else -1.0 / (3.0 * k1)
    disc = 9.0 * k1 * k1 - 20.0 * k2
    if disc < 0.0:
        return math.inf
    sq = math.sqrt(disc)
    roots = [(-3.0 * k1 - sq) / (10.0 * k2), (-3.0 * k1 + sq) / (10.0 * k2)]
    pos = [s for s in roots if s > 0.0]
    return min(pos) if pos else math.inf


def distort_normalized(xy, k1: float, k2: float = 0.0) -> np.ndarray:
    """Undistorted normalised coordinates ``[..., 2]`` to distorted ones. NaN past the
    fold-over radius (see module doc)."""
    xy = np.asarray(xy, np.float64)
    if _is_zero(k1, k2):
        return xy.copy()
    r2 = np.sum(xy * xy, axis=-1, keepdims=True)
    out = xy * (1.0 + k1 * r2 + k2 * r2 * r2)
    lim = max_valid_r2(k1, k2)
    if math.isfinite(lim):
        out = np.where(r2 <= lim, out, np.nan)
    return out


def undistort_normalized(xy, k1: float, k2: float = 0.0) -> np.ndarray:
    """Distorted normalised coordinates ``[..., 2]`` to undistorted ones.

    Newton's method on the radius, r_u (1 + k1 r_u^2 + k2 r_u^4) = r_d, started at
    r_d and kept inside the monotone domain, so it converges where OpenCV's
    fixed-point ``undistortPoints`` (5 iterations by default) can stall at the edges
    of a strongly distorted wide shot. NaN for a radius the lens never records."""
    xd = np.asarray(xy, np.float64)
    if _is_zero(k1, k2):
        return xd.copy()
    rd = np.sqrt(np.sum(xd * xd, axis=-1, keepdims=True))
    lim = max_valid_r2(k1, k2)
    r_hi = math.sqrt(lim) if math.isfinite(lim) else math.inf
    rd_max = r_hi * (1.0 + k1 * lim + k2 * lim * lim) if math.isfinite(lim) else math.inf
    ru = rd.copy()
    for _ in range(NEWTON_ITERS):
        r2 = ru * ru
        f = ru * (1.0 + k1 * r2 + k2 * r2 * r2) - rd
        df = 1.0 + 3.0 * k1 * r2 + 5.0 * k2 * r2 * r2
        ru = ru - f / np.where(np.abs(df) > 1e-12, df, 1e-12)
        if math.isfinite(r_hi):
            ru = np.clip(ru, 0.0, r_hi)
        else:
            ru = np.maximum(ru, 0.0)
    scale = np.where(rd > 1e-15, ru / np.where(rd > 1e-15, rd, 1.0), 1.0)
    out = xd * scale
    if math.isfinite(rd_max):
        out = np.where(rd <= rd_max, out, np.nan)
    return out


def _to_normalized(uv, K) -> np.ndarray:
    K = np.asarray(K, np.float64)
    uv = np.asarray(uv, np.float64)
    return np.stack([(uv[..., 0] - K[0, 2]) / K[0, 0], (uv[..., 1] - K[1, 2]) / K[1, 1]], axis=-1)


def _to_pixels(xy, K) -> np.ndarray:
    K = np.asarray(K, np.float64)
    return np.stack([xy[..., 0] * K[0, 0] + K[0, 2], xy[..., 1] * K[1, 1] + K[1, 2]], axis=-1)


def distort_pixels(uv, K, k1: float, k2: float = 0.0) -> np.ndarray:
    """Pixels a pinhole camera with ``K`` would see to the pixels the lens records."""
    if _is_zero(k1, k2):
        return np.asarray(uv, np.float64).copy()
    return _to_pixels(distort_normalized(_to_normalized(uv, K), k1, k2), K)


def undistort_pixels(uv, K, k1: float, k2: float = 0.0) -> np.ndarray:
    """Recorded pixels to the pixels a pinhole camera with the same ``K`` would see.
    This is the one call a detection (box foot, keypoint, paint) needs before any
    pinhole maths: triangulation, a ray to the ground, a homography."""
    if _is_zero(k1, k2):
        return np.asarray(uv, np.float64).copy()
    return _to_pixels(undistort_normalized(_to_normalized(uv, K), k1, k2), K)


def remap_tables(K, k1: float, k2: float, width: int, height: int, *, to: str = "film"):
    """``(map_x, map_y)`` float32 tables for ``cv2.remap``.

    ``to="film"``: warp a PINHOLE image (a render) into the film's geometry; each
    output (recorded) pixel looks up its undistorted position. ``to="pinhole"``:
    warp the film into a pinhole image. Pixels with no source get -1 (cv2.remap's
    border value then fills them). Use one table per frame, since k1 follows zoom."""
    u, v = np.meshgrid(np.arange(width, dtype=np.float64), np.arange(height, dtype=np.float64))
    uv = np.stack([u, v], axis=-1)
    if to == "film":
        src = undistort_pixels(uv, K, k1, k2)
    elif to == "pinhole":
        src = distort_pixels(uv, K, k1, k2)
    else:
        raise ValueError(f"remap_tables: to must be 'film' or 'pinhole', got {to!r}")
    src = np.where(np.isfinite(src), src, -1.0)
    return src[..., 0].astype(np.float32), src[..., 1].astype(np.float32)


@dataclass(frozen=True)
class LensModel:
    """One clip's lens: radial distortion as a function of the frame's focal length.

    ``lam1`` (and ``lam2``) are the radial coefficients with r measured in
    half-diagonals of the image, at focal length ``f_ref`` px. ``slope`` is
    d lam1 / d ln(f), for a lens whose barrel fades as it zooms in; the log focal is
    clamped to ``[f_lo, f_hi]``, the zoom range the fit saw, so it never extrapolates.
    """
    lam1: float
    lam2: float = 0.0
    f_ref: float = 1.0
    slope: float = 0.0
    f_lo: float = 0.0
    f_hi: float = math.inf

    def lam_at(self, fx: float) -> float:
        if self.slope == 0.0:
            return self.lam1
        f = min(max(float(fx), self.f_lo), self.f_hi)
        return self.lam1 + self.slope * math.log(f / self.f_ref)

    def k(self, fx: float, width: int, height: int) -> Dist:
        """OpenCV (k1, k2) for a frame with focal ``fx`` px in a ``width x height`` image."""
        h = 0.5 * math.hypot(width, height)
        s = (float(fx) / h) ** 2
        return self.lam_at(fx) * s, self.lam2 * s * s

    @property
    def is_zero(self) -> bool:
        return self.lam1 == 0.0 and self.lam2 == 0.0 and self.slope == 0.0

    def to_array(self) -> np.ndarray:
        return np.array([self.lam1, self.lam2, self.f_ref, self.slope, self.f_lo, self.f_hi], np.float64)

    @classmethod
    def from_array(cls, a) -> LensModel:
        a = np.asarray(a, np.float64).reshape(-1)
        if a.shape != (6,):
            raise ValueError(f"LensModel.from_array: expected 6 values, got {a.shape}")
        return cls(*(float(v) for v in a))

    def to_dict(self) -> dict:
        return {"model": "brown_radial_px", "lam1": self.lam1, "lam2": self.lam2, "f_ref": self.f_ref,
                "slope": self.slope, "f_lo": self.f_lo,
                "f_hi": None if math.isinf(self.f_hi) else self.f_hi}

    @classmethod
    def from_dict(cls, d: dict) -> LensModel:
        if d.get("model", "brown_radial_px") != "brown_radial_px":
            raise ValueError(f"LensModel: unknown model {d.get('model')!r}")
        f_hi = d.get("f_hi")
        return cls(lam1=float(d["lam1"]), lam2=float(d.get("lam2", 0.0)), f_ref=float(d.get("f_ref", 1.0)),
                   slope=float(d.get("slope", 0.0)), f_lo=float(d.get("f_lo", 0.0)),
                   f_hi=math.inf if f_hi is None else float(f_hi))
