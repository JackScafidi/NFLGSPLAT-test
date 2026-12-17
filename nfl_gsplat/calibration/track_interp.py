"""A camera track read at fractional frames (the sub-frame clip offset, C13).

WHY. The endzone clip runs a whole number of frames off the sideline's only if the two cameras
are genlocked; otherwise the true offset is fractional, and half a frame at 59.94 fps is about
7 cm for a runner at 8 m/s, all of it along the sideline's ray once depth snap or triangulation
uses the endzone view. To place the endzone observation at sideline time ``f`` the camera has to
be read between two of its own frames.

HOW. Between frames ``i`` and ``i + 1`` (weight ``a``): rotation by spherical linear
interpolation of the relative rotation (``R_i exp(a log(R_i^T R_{i+1}))``), focal length
geometrically (zoom is multiplicative), principal point and camera centre linearly, then
``t = -R C``. Interpolating K, R and t entry by entry instead would leave R off SO(3) and move the
centre off the tripod inside a pan. Both neighbouring frames must be solved (conf > 0) and in
range; nothing is clamped.
"""
from __future__ import annotations

import numpy as np

from nfl_gsplat.errors import CalibrationError


def _so3_log(R: np.ndarray) -> np.ndarray:
    """[N, 3, 3] rotations -> [N, 3] rotation vectors (stable near 0 and below pi)."""
    tr = np.clip((np.trace(R, axis1=1, axis2=2) - 1.0) * 0.5, -1.0, 1.0)
    ang = np.arccos(tr)
    w = np.stack([R[:, 2, 1] - R[:, 1, 2], R[:, 0, 2] - R[:, 2, 0], R[:, 1, 0] - R[:, 0, 1]], axis=1)
    s = np.sin(ang)
    small = s < 1e-8
    scale = np.where(small, 0.5, ang / np.where(small, 1.0, 2.0 * s))
    if np.any(ang > np.pi - 1e-4):
        raise CalibrationError("camera rotated by ~180 degrees between two frames; the track is broken there")
    return w * scale[:, None]


def _so3_exp(w: np.ndarray) -> np.ndarray:
    """[N, 3] rotation vectors -> [N, 3, 3] rotations (Rodrigues)."""
    th = np.linalg.norm(w, axis=1)
    small = th < 1e-12
    k = w / np.where(small, 1.0, th)[:, None]
    Kx = np.zeros((len(w), 3, 3))
    Kx[:, 0, 1], Kx[:, 0, 2] = -k[:, 2], k[:, 1]
    Kx[:, 1, 0], Kx[:, 1, 2] = k[:, 2], -k[:, 0]
    Kx[:, 2, 0], Kx[:, 2, 1] = -k[:, 1], k[:, 0]
    s, c = np.sin(th)[:, None, None], np.cos(th)[:, None, None]
    out = np.eye(3)[None] + s * Kx + (1.0 - c) * (Kx @ Kx)
    out[small] = np.eye(3)
    return out


def frames_ok(track, times) -> np.ndarray:
    """Which fractional frames have both neighbouring frames in range and solved (conf > 0).

    A whole frame needs only itself."""
    t = np.asarray(times, float).reshape(-1)
    n = len(track.conf)
    conf = np.asarray(track.conf, float)
    i0 = np.floor(t).astype(np.int64)
    whole = t == i0
    i1 = np.where(whole, i0, i0 + 1)
    ok = np.isfinite(t) & (i0 >= 0) & (i1 < n)
    ok[ok] &= (conf[i0[ok]] > 0) & (conf[i1[ok]] > 0)
    return ok


def interpolate_cameras(track, times) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(K [N,3,3], R [N,3,3], t [N,3])`` of ``track`` at fractional ``times`` [N].

    Raises CalibrationError for a time outside the track or next to an unsolved frame
    (check with :func:`frames_ok` first); whole frames return the stored camera exactly."""
    t = np.asarray(times, float).reshape(-1)
    ok = frames_ok(track, t)
    if not ok.all():
        bad = t[~ok][:5]
        raise CalibrationError(
            f"camera track read at {len(t) - int(ok.sum())} fractional frames outside its solved range "
            f"(first: {bad.tolist()}; track has {len(track.conf)} frames). Filter with frames_ok().")
    K = np.asarray(track.K, float)
    R = np.asarray(track.R, float)
    tv = np.asarray(track.t, float)
    i0 = np.floor(t).astype(np.int64)
    a = t - i0
    i1 = np.minimum(i0 + 1, len(track.conf) - 1)
    a = np.where(i1 == i0, 0.0, a)                              # a whole last frame needs no neighbour
    R0, R1 = R[i0], R[i1]
    Ri = R0 @ _so3_exp(a[:, None] * _so3_log(np.swapaxes(R0, 1, 2) @ R1))
    C0 = -np.einsum("nji,nj->ni", R0, tv[i0])
    C1 = -np.einsum("nji,nj->ni", R1, tv[i1])
    C = (1.0 - a)[:, None] * C0 + a[:, None] * C1
    Ki = (1.0 - a)[:, None, None] * K[i0] + a[:, None, None] * K[i1]
    for r, c in ((0, 0), (1, 1)):                               # focal: geometric (zoom multiplies)
        Ki[:, r, c] = np.exp((1.0 - a) * np.log(K[i0, r, c]) + a * np.log(K[i1, r, c]))
    ti = -np.einsum("nij,nj->ni", Ri, C)
    whole = a == 0.0
    Ki[whole], Ri[whole], ti[whole] = K[i0[whole]], R0[whole], tv[i0[whole]]
    return Ki, Ri, ti


def interpolate_camera(track, time: float):
    """One fractional frame as ``(CameraIntrinsics, CameraPose)``, like ``CameraTrack.at``."""
    from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose

    K, R, t = interpolate_cameras(track, [time])
    intr = CameraIntrinsics(fx=float(K[0, 0, 0]), fy=float(K[0, 1, 1]), cx=float(K[0, 0, 2]),
                            cy=float(K[0, 1, 2]), width=int(track.width), height=int(track.height))
    return intr, CameraPose(R=R[0], t=t[0])
