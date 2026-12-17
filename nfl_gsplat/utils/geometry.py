"""CPU-only geometry helpers. No torch imports — safe from every conda env.

Conventions:
- World frame: right-handed, metric (meters), origin at field center,
  +X toward home endzone, +Z up.
- Camera pose: R (3,3) rotation world->camera, t (3,) translation world->camera.
  I.e. x_cam = R @ x_world + t.  Camera center c_world = -R.T @ t.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from nfl_gsplat.utils.lens import distort_normalized, undistort_pixels

Vec3 = np.ndarray       # shape (3,)
Mat3 = np.ndarray       # shape (3, 3)
Mat3x4 = np.ndarray     # shape (3, 4) = [R | t]


@dataclass(frozen=True)
class CameraIntrinsics:
    fx: float
    fy: float
    cx: float
    cy: float
    width: int
    height: int
    # Radial lens distortion (utils.lens, OpenCV convention). Zero is the pinhole
    # camera every file written before distortion existed describes.
    k1: float = 0.0
    k2: float = 0.0

    @property
    def dist(self) -> tuple[float, float] | None:
        """``(k1, k2)``, or None for a pinhole camera: what the projection helpers take."""
        return None if (self.k1 == 0.0 and self.k2 == 0.0) else (self.k1, self.k2)

    def K(self) -> Mat3:
        return np.array(
            [[self.fx, 0.0, self.cx],
             [0.0, self.fy, self.cy],
             [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )


@dataclass(frozen=True)
class CameraPose:
    R: Mat3                 # (3,3), world -> camera
    t: Vec3                 # (3,), world -> camera

    def center_world(self) -> Vec3:
        return -self.R.T @ self.t

    def extrinsic_3x4(self) -> Mat3x4:
        return np.concatenate([self.R, self.t.reshape(3, 1)], axis=1)


def _has_dist(dist) -> bool:
    return dist is not None and (float(dist[0]) != 0.0 or float(dist[1]) != 0.0)


def undistort_uv(uv: np.ndarray, K: Mat3, dist=None) -> np.ndarray:
    """Recorded pixels ``[..., 2]`` to the pixels a pinhole camera with ``K`` sees.
    Identity when ``dist`` is None or zero. Apply it to a detection BEFORE any pinhole
    maths on it (triangulation, ground rays, homographies)."""
    if not _has_dist(dist):
        return np.asarray(uv, dtype=np.float64)
    return undistort_pixels(uv, K, float(dist[0]), float(dist[1]))


def project_points(points_w: np.ndarray, K: Mat3, R: Mat3, t: Vec3, dist=None) -> np.ndarray:
    """Project Nx3 world points to Nx2 pixel coords. Points behind the camera
    (z_cam <= 0) return (NaN, NaN). With ``dist = (k1, k2)`` the pixels are the
    ones the distorted lens records (NaN past the lens's fold-over radius)."""
    pts = np.asarray(points_w, dtype=np.float64).reshape(-1, 3)
    x_cam = pts @ R.T + t.reshape(1, 3)
    z = x_cam[:, 2]
    uv = np.full((pts.shape[0], 2), np.nan, dtype=np.float64)
    front = z > 1e-6
    xy = x_cam[front, :2] / z[front, None]
    if _has_dist(dist):
        xy = distort_normalized(xy, float(dist[0]), float(dist[1]))
    hom = np.concatenate([xy, np.ones((xy.shape[0], 1))], axis=1)
    uv_front = hom @ K.T
    uv[front] = uv_front[:, :2]
    return uv


def backproject_ray(uv: np.ndarray, K: Mat3, R: Mat3, t: Vec3, dist=None) -> tuple[Vec3, Vec3]:
    """Return (origin_world, direction_world_unit) for a pixel ray.

    origin = camera center; direction points *into* the scene. ``uv`` is a
    recorded pixel; with ``dist`` it is undistorted first.
    """
    uv = undistort_uv(np.asarray(uv, dtype=np.float64).reshape(2), K, dist)
    Kinv = np.linalg.inv(K)
    d_cam = Kinv @ np.array([uv[0], uv[1], 1.0])
    d_world = R.T @ d_cam
    d_world /= np.linalg.norm(d_world) + 1e-12
    origin = -R.T @ t
    return origin, d_world


def project_to_plane_z0(
    uv: np.ndarray,
    K: Mat3,
    R: Mat3,
    t: Vec3,
    dist=None,
) -> np.ndarray:
    """Intersect pixel ray with the Z=0 world plane.

    Returns (x, y) in world meters, or (NaN, NaN) if the ray is ~parallel
    to the plane or intersects behind the camera.
    """
    origin, direction = backproject_ray(uv, K, R, t, dist)
    if abs(direction[2]) < 1e-9:
        return np.array([np.nan, np.nan])
    s = -origin[2] / direction[2]
    if s <= 0:
        return np.array([np.nan, np.nan])
    hit = origin + s * direction
    return hit[:2]


def reprojection_rms(
    world_pts: np.ndarray,
    uv_gt: np.ndarray,
    K: Mat3,
    R: Mat3,
    t: Vec3,
    dist=None,
) -> float:
    """Root-mean-square reprojection error in pixels (recorded pixels with ``dist``)."""
    uv_pred = project_points(world_pts, K, R, t, dist)
    mask = np.isfinite(uv_pred).all(axis=1)
    err = uv_pred[mask] - uv_gt[mask]
    return float(np.sqrt(np.mean(np.sum(err * err, axis=1)))) if mask.any() else float("inf")


def foot_point_from_bbox(bbox_xyxy: np.ndarray) -> np.ndarray:
    """Return (u, v) = bottom-center of an axis-aligned bbox."""
    x1, y1, x2, y2 = bbox_xyxy
    return np.array([0.5 * (x1 + x2), y2], dtype=np.float64)


def point_in_field_rect(xy: np.ndarray, length_m: float, width_m: float, buffer_m: float = 0.0) -> bool:
    """True iff (x, y) world meters lies inside the playing field + buffer."""
    hx = 0.5 * length_m + buffer_m
    hy = 0.5 * width_m + buffer_m
    return bool(abs(xy[0]) <= hx and abs(xy[1]) <= hy)


def triangulate_two_views(
    uv0: np.ndarray, uv1: np.ndarray,
    P0: Mat3x4, P1: Mat3x4,
) -> np.ndarray:
    """Linear two-view triangulation. Takes ``[u, v]`` pixel pairs and 3x4
    projection matrices ``P = K @ [R|t]``; returns Nx3 world points.

    PINHOLE pixels: a recorded detection from a lens with distortion goes through
    :func:`undistort_uv` first. One batched SVD over all N points.
    """
    uv0 = np.asarray(uv0, dtype=np.float64).reshape(-1, 2)
    uv1 = np.asarray(uv1, dtype=np.float64).reshape(-1, 2)
    P0 = np.asarray(P0, dtype=np.float64)
    P1 = np.asarray(P1, dtype=np.float64)
    if uv0.shape[0] == 0:
        return np.zeros((0, 3), dtype=np.float64)
    A = np.stack([
        uv0[:, 0:1] * P0[2] - P0[0],
        uv0[:, 1:2] * P0[2] - P0[1],
        uv1[:, 0:1] * P1[2] - P1[0],
        uv1[:, 1:2] * P1[2] - P1[1],
    ], axis=1)                                            # [N, 4, 4]
    _, _, Vt = np.linalg.svd(A)
    X = Vt[:, -1]                                         # [N, 4]
    return X[:, :3] / X[:, 3:4]
