"""Two-view triangulation of body joints with per-joint validity mask.

Inputs (one per camera, same ordering of frames and joints):

- ``uv      [T, J, 2]`` pixel observations, as RECORDED (with the lens's distortion)
- ``conf    [T, J]``    per-joint regressor confidence

Shared:

- ``cameras {cam: CameraTrack}``

Outputs:

- ``joints3d [T, J, 3]`` triangulated world-frame joints (NaN where invalid)
- ``valid    [T, J]``    bool mask
- ``reproj   [T, J, C]`` per-camera reprojection error in pixels

A (t, j) observation is **invalidated** if:
  * confidence in *any* contributing camera is below ``conf_min``, or
  * reprojection error in *any* contributing camera exceeds ``reproj_px_max``.

LENS. A camera track with a lens has its observations undistorted with that
frame's ``(k1, k2)`` before the (pinhole) triangulation, and the reprojection
error is measured in recorded pixels (the point projected through the lens) so
``reproj_px_max`` keeps its meaning. A pinhole track takes the old path exactly.

This conservative policy is what lets the downstream SMPL-X fit trust the
residuals — one bad joint can pull a whole pose off by tens of centimetres.

Two solvers, picked by ``TriangulationConfig.method``:

- ``"dlt"`` (default, unchanged): the plain linear DLT on raw pixels, one
  frame at a time (``utils.geometry.triangulate_two_views``).
- ``"weighted"``: :func:`triangulate_joints_two_view_weighted` -- the same
  DLT over all ``[T, J]`` at once, on normalised coordinates, with each
  view's rows weighted by its confidence and by its depth so the algebraic
  error approximates pixel reprojection error, an explicit cheirality test,
  and a per-frame left/right label check between the views.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np

from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.utils.geometry import (
    project_points,
    triangulate_two_views,
    undistort_uv,
)


METHODS = ("dlt", "weighted")

# SMPL-X body joints that come in left/right pairs (pose.forward_kinematics
# order): hips, knees, ankles, feet, collars, shoulders, elbows, wrists. A
# body-wide label flip swaps every one of them, the ones COCO cannot see
# (feet, collars) included, so a regressor's joints swap consistently too.
LR_PAIRS: tuple[tuple[int, int], ...] = (
    (1, 2), (4, 5), (7, 8), (10, 11), (13, 14), (16, 17), (18, 19), (20, 21),
)


@dataclass(frozen=True)
class TriangulationConfig:
    reproj_px_max: float = 20.0
    conf_min: float = 0.3
    # "dlt" keeps the original per-frame solver; "weighted" selects
    # triangulate_joints_two_view_weighted (05n --weighted-dlt).
    method: str = "dlt"
    # weighted only: depth-reweighting passes after the first solve (Hartley &
    # Sturm's iterative linear method); 2 is converged to <1e-3 px on the
    # synthetic broadcast rig in tests/test_triangulate_weighted.py.
    refine_iters: int = 2
    # weighted only: view B's left/right labels are swapped in a frame when
    # that cuts the mean reprojection error of the paired joints to below
    # this fraction of the as-labelled error. Under 1 so a frame where the
    # geometry cannot tell the labellings apart (the limb's left-right axis
    # lying in the epipolar plane) keeps the detector's labels rather than
    # flipping on noise. 0 turns the check off.
    lr_swap_ratio: float = 0.5


@dataclass(frozen=True)
class TriangulationResult:
    joints3d: np.ndarray   # [T, J, 3], NaN where invalid
    valid: np.ndarray      # [T, J] bool
    reproj: np.ndarray     # [T, J, C] pixels (NaN where cam not used)
    # weighted only: [T] bool, frames whose second-view L/R labels were swapped
    lr_swapped: np.ndarray | None = None


def triangulate_joints_two_view(
    observations: Mapping[str, Mapping[str, np.ndarray]],
    cameras: Mapping[str, CameraTrack],
    cfg: TriangulationConfig,
) -> TriangulationResult:
    """Triangulate joints from exactly two synchronized cameras.

    ``observations`` maps ``cam_name → {"uv": [T, J, 2], "conf": [T, J]}``.
    Cameras present in ``observations`` must also be keys of ``cameras``.
    ``cfg.method == "weighted"`` hands over to
    :func:`triangulate_joints_two_view_weighted`.
    """
    if cfg.method not in METHODS:
        raise ValueError(f"TriangulationConfig.method must be one of {METHODS}, got {cfg.method!r}")
    if cfg.method == "weighted":
        return triangulate_joints_two_view_weighted(observations, cameras, cfg)
    cam_names = list(observations.keys())
    if len(cam_names) != 2:
        raise ValueError(
            f"triangulate_joints_two_view requires exactly 2 cameras, got {len(cam_names)}"
        )
    a, b = cam_names
    uv_a = np.asarray(observations[a]["uv"], dtype=np.float64)
    uv_b = np.asarray(observations[b]["uv"], dtype=np.float64)
    conf_a = np.asarray(observations[a]["conf"], dtype=np.float64)
    conf_b = np.asarray(observations[b]["conf"], dtype=np.float64)
    if uv_a.shape != uv_b.shape:
        raise ValueError(f"cam uv shapes disagree: {uv_a.shape} vs {uv_b.shape}")
    T, J = uv_a.shape[:2]

    joints3d = np.full((T, J, 3), np.nan, dtype=np.float64)
    valid = np.zeros((T, J), dtype=bool)
    reproj = np.full((T, J, 2), np.nan, dtype=np.float64)

    X = np.full((T, J, 3), np.nan, dtype=np.float64)
    err_a = np.full((T, J), np.nan, dtype=np.float64)
    err_b = np.full((T, J), np.nan, dtype=np.float64)
    for t in range(T):
        ia, pa = cameras[a].at(t)
        ib, pb = cameras[b].at(t)
        Ka, Ra, ta = ia.K(), pa.R, pa.t
        Kb, Rb, tb = ib.K(), pb.R, pb.t
        Pa = Ka @ pa.extrinsic_3x4()
        Pb = Kb @ pb.extrinsic_3x4()
        da, db = ia.dist, ib.dist                                   # None: pinhole
        Xt = triangulate_two_views(undistort_uv(uv_a[t], Ka, da), undistort_uv(uv_b[t], Kb, db),
                                   Pa, Pb)                          # [J, 3]
        X[t] = Xt
        err_a[t] = np.linalg.norm(project_points(Xt, Ka, Ra, ta, da) - uv_a[t], axis=-1)
        err_b[t] = np.linalg.norm(project_points(Xt, Kb, Rb, tb, db) - uv_b[t], axis=-1)
    reproj[..., 0] = err_a
    reproj[..., 1] = err_b

    ok_conf = (conf_a >= cfg.conf_min) & (conf_b >= cfg.conf_min)
    ok_reproj = np.isfinite(err_a) & np.isfinite(err_b) \
        & (err_a <= cfg.reproj_px_max) & (err_b <= cfg.reproj_px_max)
    ok_in_front = np.isfinite(X).all(axis=-1)
    valid = ok_conf & ok_reproj & ok_in_front

    joints3d[~valid] = np.nan
    joints3d[valid] = X[valid]
    return TriangulationResult(joints3d=joints3d, valid=valid, reproj=reproj)


# --- Weighted, normalised, batched DLT (method="weighted") -------------------
#
# Sources (primary):
# - R. I. Hartley, "In defense of the eight-point algorithm", IEEE TPAMI
#   19(6):580-593, 1997, https://doi.org/10.1109/34.601246 -- translate image
#   points to their centroid and scale them to mean distance sqrt(2) before a
#   linear solve; the raw-pixel system is badly conditioned and its least
#   squares solution biased by the coordinate scale.
# - R. Hartley and A. Zisserman, Multiple View Geometry in Computer Vision,
#   2nd ed., Cambridge University Press, 2004, ch. 12 (Structure computation):
#   the homogeneous linear triangulation method (sec. 12.2) and the observation
#   that its algebraic error is the image error scaled by the point's depth.
# - R. I. Hartley and P. Sturm, "Triangulation", Computer Vision and Image
#   Understanding 68(2):146-157, 1997, https://doi.org/10.1006/cviu.1997.0547 --
#   the iterative linear method: re-solve with each view's rows divided by the
#   depth from the previous solve, so the minimised error becomes the image
#   reprojection error.

def _hartley_normaliser(uv: np.ndarray, observed: np.ndarray) -> tuple[np.ndarray, float]:
    """Similarity ``T`` (3x3) and its scale ``s`` taking one view's observed
    points to centroid 0, mean distance sqrt(2) (Hartley 1997, sec. 5).

    One transform per view for the whole batch: it is applied to both the
    pixel and the projection matrix of every row, so it may be any similarity;
    the batch's own spread is the conditioning Hartley prescribes. A batch with
    no spread (zero or one distinct point) has nothing to condition: identity
    scale, which changes nothing on exact data.
    """
    pts = uv[observed]
    if len(pts) == 0:
        return np.eye(3), 1.0
    c = pts.mean(axis=0)
    d = float(np.linalg.norm(pts - c, axis=1).mean())
    s = float(np.sqrt(2.0) / d) if d > 0 else 1.0
    T = np.array([[s, 0.0, -s * c[0]], [0.0, s, -s * c[1]], [0.0, 0.0, 1.0]])
    return T, s


def weighted_dlt(
    uv: np.ndarray,
    conf: np.ndarray,
    P: np.ndarray,
    *,
    refine_iters: int = 2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Batched, confidence-weighted, normalised homogeneous DLT over V views.

    ``uv [N, V, 2]`` pixels, ``conf [N, V]``, ``P [N, V, 3, 4]`` with
    ``P = K [R | t]`` and K's last row ``(0, 0, 1)`` (so ``P[2] . X`` is the
    camera-frame depth). Returns ``X [N, 3]``, ``depth [N, V]`` (metres along
    each camera's axis; <= 0 is behind it) and ``reproj [N, V]`` (pixels).
    A view with ``conf <= 0`` or non-finite pixels contributes no rows; a
    point with fewer than two contributing views comes back NaN.

    Weighting. Row pair v is scaled by ``sqrt(conf_v)``: if confidence is read
    as a precision (inverse variance) of the keypoint, weighted least squares
    multiplies each residual by the square root of its precision, so the
    squared error is weighted by ``conf`` itself. Scaling rows by ``conf``
    would weight squared error by ``conf**2`` and let a 0.9-vs-0.3 split act
    like 9:1 instead of 3:1 -- stronger than a detector score that is not a
    calibrated variance supports.

    Depth. A DLT row's residual is the image residual times the point's depth
    in that camera (H&Z sec. 12.2), so a camera 80 m off outweighs one 40 m off
    2:1 for no reason. After the first solve each view's rows are divided by
    its depth and the system re-solved (Hartley & Sturm 1997's iterative linear
    method), ``refine_iters`` times; the minimised quantity is then the
    confidence-weighted pixel reprojection error.

    Normalisation. Image points: Hartley's similarity per view. World point:
    the 4 columns of each 4x4 system are scaled to unit norm before the SVD and
    the scale undone after (a diagonal change of world coordinates), because
    with ~9000 px focal lengths and a field-centred frame the translation
    column of ``K [R | t]`` is ~1e2 larger than the rotation columns.
    """
    uv = np.asarray(uv, dtype=np.float64)
    conf = np.asarray(conf, dtype=np.float64)
    P = np.asarray(P, dtype=np.float64)
    N, V = conf.shape
    if uv.shape != (N, V, 2) or P.shape != (N, V, 3, 4):
        raise ValueError(f"weighted_dlt shapes: uv {uv.shape}, conf {conf.shape}, P {P.shape}; "
                         "want [N, V, 2], [N, V], [N, V, 3, 4]")
    if refine_iters < 0:
        raise ValueError(f"refine_iters must be >= 0, got {refine_iters}")
    observed = (conf > 0) & np.isfinite(uv).all(axis=-1) & np.isfinite(P).all(axis=(-2, -1))
    uv0 = np.where(observed[..., None], uv, 0.0)
    P0 = np.where(observed[..., None, None], P, 0.0)

    xn = np.empty_like(uv0)
    Pn = np.empty_like(P0)
    s_view = np.empty(V)
    for v in range(V):
        T, s = _hartley_normaliser(uv0[:, v], observed[:, v])
        xn[:, v] = uv0[:, v] * s + T[:2, 2]
        Pn[:, v] = np.einsum("ab,nbc->nac", T, P0[:, v])
        s_view[v] = s
    # Two rows per view (H&Z eq. 12.1 with the cross product's third row dropped).
    rows = np.stack([
        xn[..., 0, None] * Pn[..., 2, :] - Pn[..., 0, :],
        xn[..., 1, None] * Pn[..., 2, :] - Pn[..., 1, :],
    ], axis=2)                                               # [N, V, 2, 4]
    # sqrt(conf) and 1/s put each row's residual in pixel units x depth.
    base_w = np.where(observed, np.sqrt(np.clip(conf, 0.0, None)), 0.0) / s_view[None, :]
    w = base_w
    Xh = np.full((N, 4), np.nan)
    for it in range(refine_iters + 1):
        A = (rows * w[..., None, None]).reshape(N, 2 * V, 4)
        col = np.linalg.norm(A, axis=1)                      # [N, 4]
        D = 1.0 / np.where(col > 0, col, 1.0)
        _, _, Vt = np.linalg.svd(A * D[:, None, :])
        Xh = Vt[:, -1, :] * D                                # [N, 4]
        if it == refine_iters:
            break
        # |P3 . Xh| is depth x Xh[3]: the common factor Xh[3] does not change the
        # null vector, so the views' relative weights are exactly 1/depth.
        dep = np.abs(np.einsum("nvk,nk->nv", P0[..., 2, :], Xh))
        scale = np.max(dep, axis=1, keepdims=True)
        dep = np.where(dep > 1e-12 * np.where(scale > 0, scale, 1.0), dep, np.inf)
        w = base_w / dep
        w = np.where(np.isfinite(w), w, 0.0)

    with np.errstate(divide="ignore", invalid="ignore"):
        X = Xh[:, :3] / Xh[:, 3:4]
    n_views = observed.sum(axis=1)
    X[(n_views < 2) | ~np.isfinite(X).all(axis=1)] = np.nan
    Xh1 = np.concatenate([X, np.ones((N, 1))], axis=1)
    proj = np.einsum("nvab,nb->nva", P, Xh1)                 # [N, V, 3]
    depth = proj[..., 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        uv_hat = proj[..., :2] / depth[..., None]
        reproj = np.linalg.norm(uv_hat - uv, axis=-1)
    reproj[(depth <= 0) | ~observed] = np.nan
    return X, depth, reproj


def _projections(track, T: int) -> np.ndarray:
    """``[T, 3, 4]`` P = K [R | t] for rows 0..T-1 of a CameraTrack-like ``.at``."""
    out = np.empty((T, 3, 4))
    for t in range(T):
        intr, pose = track.at(t)
        out[t] = intr.K() @ pose.extrinsic_3x4()
    return out


def _undistorted(uv: np.ndarray, track, T: int) -> np.ndarray:
    """``[T, J, 2]`` observations of rows 0..T-1 undistorted by that frame's lens (``intr.dist``; None:
    pinhole, the pixels as given), once, before the weighted DLT's normalisation and weighting."""
    out = np.array(uv, dtype=np.float64, copy=True)
    for t in range(T):
        intr, _ = track.at(t)
        if intr.dist is not None:
            out[t] = undistort_uv(out[t], intr.K(), intr.dist)
    return out


def _lr_permutation(J: int) -> np.ndarray:
    perm = np.arange(J)
    for left, right in LR_PAIRS:
        if right < J:
            perm[left], perm[right] = right, left
    return perm


def triangulate_joints_two_view_weighted(
    observations: Mapping[str, Mapping[str, np.ndarray]],
    cameras: Mapping[str, CameraTrack],
    cfg: TriangulationConfig,
) -> TriangulationResult:
    """``method="weighted"``: :func:`weighted_dlt` over all ``[T, J]`` at once,
    the same gates as the plain path plus cheirality, and a per-frame
    left/right label check.

    Gates. A joint needs ``conf >= conf_min`` in both views (two views are the
    minimum; the weighting decides how much each counts above that), pixel
    reprojection ``<= reproj_px_max`` in both (in pixels of the undistorted image for a camera with a
    lens), and depth > 0 in both cameras
    (H&Z sec. 12.1: a point behind a camera is not a reconstruction of what it
    saw). The plain path gets the last only implicitly, through
    ``project_points`` returning NaN behind the camera.

    Left/right. A keypoint detector can label the whole skeleton mirror-wise in
    one view (front taken for back; keypoint_filter's docstring measures 2-4
    frame flips on a player running at the camera). Triangulating a left knee
    in one view with the right knee in the other puts the point between the
    legs at the wrong depth, with a reprojection error the size of the leg
    spacing. Per frame, the paired joints (``LR_PAIRS``, those observed in both
    views) are triangulated with view B's labels as given and with all of them
    swapped, and the swap is kept when it cuts their mean
    reprojection error below ``lr_swap_ratio`` of the as-given one. One
    decision for the whole body, not one per pair: a detector flip is a flip of
    the whole skeleton, all pairs' left-right axes are near parallel so their
    evidence adds (~sqrt(8) more than one pair's against keypoint noise), and a
    per-pair test would also "fix" legs or arms that really cross. Two views
    cannot say WHICH view flipped: after a swap the geometry is right and the
    3-D handedness is view A's.
    """
    cam_names = list(observations.keys())
    if len(cam_names) != 2:
        raise ValueError(
            f"triangulate_joints_two_view_weighted requires exactly 2 cameras, got {len(cam_names)}"
        )
    if not 0.0 <= cfg.lr_swap_ratio <= 1.0:
        raise ValueError(f"lr_swap_ratio must be in [0, 1] (0 = off), got {cfg.lr_swap_ratio}")
    a, b = cam_names
    uv_a = np.asarray(observations[a]["uv"], dtype=np.float64)
    uv_b = np.asarray(observations[b]["uv"], dtype=np.float64)
    conf_a = np.asarray(observations[a]["conf"], dtype=np.float64)
    conf_b = np.asarray(observations[b]["conf"], dtype=np.float64)
    if uv_a.shape != uv_b.shape:
        raise ValueError(f"cam uv shapes disagree: {uv_a.shape} vs {uv_b.shape}")
    T, J = uv_a.shape[:2]
    # LENS: undistort once here; the rows, the weights and the reprojection error ``err`` below are then
    # in pinhole pixels (the plain path reports its error in recorded pixels). A pinhole track is unchanged.
    uv_a, uv_b = _undistorted(uv_a, cameras[a], T), _undistorted(uv_b, cameras[b], T)
    Pab = np.stack([_projections(cameras[a], T), _projections(cameras[b], T)], axis=1)  # [T, 2, 3, 4]
    P = np.broadcast_to(Pab[:, None], (T, J, 2, 3, 4)).reshape(T * J, 2, 3, 4)

    def solve(uvb, cb):
        uv = np.stack([uv_a, uvb], axis=2).reshape(T * J, 2, 2)
        c = np.stack([conf_a, cb], axis=2).reshape(T * J, 2)
        X, depth, err = weighted_dlt(uv, c, P, refine_iters=cfg.refine_iters)
        return X.reshape(T, J, 3), depth.reshape(T, J, 2), err.reshape(T, J, 2)

    X, depth, err = solve(uv_b, conf_b)
    swapped = np.zeros(T, dtype=bool)
    if cfg.lr_swap_ratio > 0:
        perm = _lr_permutation(J)
        uv_b_sw, conf_b_sw = uv_b[:, perm], conf_b[:, perm]
        X_sw, depth_sw, err_sw = solve(uv_b_sw, conf_b_sw)
        lr = np.array(sorted({j for pair in LR_PAIRS for j in pair if max(pair) < J}), dtype=int)
        if lr.size:
            def mean_err(e, cb):
                # Mean, not sum, over the paired joints seen in both views under
                # this labelling: when one side of a pair is missing in view B
                # (keypoint_filter zeroes a flipped limb that jumps) the two
                # labellings see different joints. A point behind a camera (NaN)
                # is as bad as it gets.
                seen = (conf_a[:, lr] >= cfg.conf_min) & (cb[:, lr] >= cfg.conf_min)       # [T, L]
                e = np.where(np.isfinite(e[:, lr]), e[:, lr], np.inf).sum(axis=-1)
                n = seen.sum(axis=1)
                with np.errstate(invalid="ignore"):
                    tot = np.where(seen, e, 0.0).sum(axis=1)
                return np.where(n > 0, tot / np.maximum(n, 1), np.nan), n

            e_given, n_given = mean_err(err, conf_b)
            e_swap, n_swap = mean_err(err_sw, conf_b_sw)
            # two joints a side at least: one joint each is too little to overrule the detector
            swapped = (n_given >= 2) & (n_swap >= 2) & (e_swap < cfg.lr_swap_ratio * e_given)
            sw = swapped[:, None]
            X = np.where(sw[..., None], X_sw, X)
            depth = np.where(sw[..., None], depth_sw, depth)
            err = np.where(sw[..., None], err_sw, err)
            conf_b = np.where(sw, conf_b_sw, conf_b)

    ok_conf = (conf_a >= cfg.conf_min) & (conf_b >= cfg.conf_min)
    ok_reproj = np.isfinite(err).all(axis=-1) & (err <= cfg.reproj_px_max).all(axis=-1)
    ok_front = (depth > 0).all(axis=-1) & np.isfinite(X).all(axis=-1)
    valid = ok_conf & ok_reproj & ok_front
    joints3d = np.where(valid[..., None], X, np.nan)
    return TriangulationResult(joints3d=joints3d, valid=valid, reproj=err, lr_swapped=swapped)
