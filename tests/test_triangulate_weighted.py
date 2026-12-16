"""TriangulationConfig(method="weighted"): the batched, confidence-weighted,
normalised two-view DLT with cheirality and the left/right label check.

The rig resembles broadcast: 1920x1080, f = 9000 px, a sideline camera ~65 m
off and up 25 m, an endzone camera ~76 m off and up 12 m, nearly orthogonal,
panning a little from frame to frame so the per-frame projection matrices are
exercised. No timing asserts.
"""
from __future__ import annotations

import numpy as np
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.compositing.preview_cpu import look_at
from nfl_gsplat.pose.triangulate import (
    LR_PAIRS,
    TriangulationConfig,
    triangulate_joints_two_view,
    weighted_dlt,
)
from tests.fixtures.generate import TEMPLATE_JOINTS_22

F_PX, W, H = 9000.0, 1920, 1080
SIDE_EYE = np.array([0.0, -60.0, 25.0])
END_EYE = np.array([-75.0, 2.0, 12.0])


def _track(eye, T: int, pan_m: float = 0.5) -> CameraTrack:
    """A camera at ``eye`` whose aim drifts ``pan_m`` metres along the field over the clip."""
    K = np.array([[F_PX, 0.0, W / 2], [0.0, F_PX, H / 2], [0.0, 0.0, 1.0]])
    Rs, ts = [], []
    for i in range(T):
        R, t = look_at(eye, (pan_m * i / max(T - 1, 1), 0.0, 1.0))
        Rs.append(R)
        ts.append(t)
    return CameraTrack(K=np.repeat(K[None], T, 0), R=np.stack(Rs), t=np.stack(ts),
                       conf=np.ones(T), width=W, height=H)


def _project(track: CameraTrack, X: np.ndarray) -> np.ndarray:
    """[T, J, 3] -> [T, J, 2], the frame's own pose; no front test (pixels of a
    point behind the camera are what a projective camera would give)."""
    p = np.einsum("tab,tjb->tja", track.R, X) + track.t[:, None]
    p = np.einsum("tab,tjb->tja", track.K, p)
    return p[..., :2] / p[..., 2:]


def _rig(T: int):
    return {"sideline": _track(SIDE_EYE, T), "endzone": _track(END_EYE, T)}


def _random_points(rng, T: int, J: int) -> np.ndarray:
    return np.concatenate([rng.uniform(-3, 3, (T, J, 2)), rng.uniform(0, 2, (T, J, 1))], axis=-1)


def _obs(tracks, X, rng, *, sigma=(0.0, 0.0), conf=(0.9, 0.9)):
    out = {}
    for (cam, track), s, c in zip(tracks.items(), sigma, conf):
        uv = _project(track, X) + rng.normal(0.0, s, X.shape[:2] + (2,))
        out[cam] = {"uv": uv, "conf": np.full(X.shape[:2], c)}
    return out


def _bodies(rng, T: int) -> np.ndarray:
    """T poses of the fixture skeleton, random yaw and root, joints jittered 5 cm."""
    yaw = rng.uniform(0, 2 * np.pi, T)
    c, s = np.cos(yaw), np.sin(yaw)
    Rz = np.zeros((T, 3, 3))
    Rz[:, 0, 0], Rz[:, 0, 1], Rz[:, 1, 0], Rz[:, 1, 1], Rz[:, 2, 2] = c, -s, s, c, 1.0
    root = np.concatenate([rng.uniform(-3, 3, (T, 2)), np.full((T, 1), 0.92)], axis=1)
    X = root[:, None] + np.einsum("tab,jb->tja", Rz, TEMPLATE_JOINTS_22)
    return X + rng.normal(0.0, 0.05, X.shape)


WEIGHTED = TriangulationConfig(method="weighted")
LOOSE = dict(reproj_px_max=np.inf, conf_min=0.05)


def test_clean_data_recovers_points_and_matches_the_plain_dlt():
    rng = np.random.default_rng(0)
    T, J = 40, 22
    tracks = _rig(T)
    X = _random_points(rng, T, J)
    obs = _obs(tracks, X, rng)
    old = triangulate_joints_two_view(obs, tracks, TriangulationConfig(reproj_px_max=1.0))
    new = triangulate_joints_two_view(obs, tracks, TriangulationConfig(reproj_px_max=1.0, method="weighted",
                                                                       lr_swap_ratio=0.0))
    assert new.valid.all() and old.valid.all()
    assert np.abs(new.joints3d - X).max() < 1e-6
    assert np.abs(new.joints3d - old.joints3d).max() < 1e-6
    assert np.nanmax(new.reproj) < 1e-4
    assert old.lr_swapped is None and not new.lr_swapped.any()


def test_default_method_is_the_plain_dlt():
    assert TriangulationConfig().method == "dlt"


def test_pixel_noise_no_worse_than_the_plain_dlt():
    rng = np.random.default_rng(1)
    T, J = 200, 22
    tracks = _rig(T)
    X = _random_points(rng, T, J)
    obs = _obs(tracks, X, rng, sigma=(2.0, 2.0))
    old = triangulate_joints_two_view(obs, tracks, TriangulationConfig(**LOOSE))
    new = triangulate_joints_two_view(obs, tracks, TriangulationConfig(**LOOSE, method="weighted",
                                                                       lr_swap_ratio=0.0))
    e_old = np.median(np.linalg.norm(old.joints3d - X, axis=-1))
    e_new = np.median(np.linalg.norm(new.joints3d - X, axis=-1))
    # measured: 2.15 cm both ways (equal confidence, similar camera distances)
    assert e_new <= 1.01 * e_old, (e_old, e_new)
    assert np.median(new.reproj) <= np.median(old.reproj) * 1.001


def test_low_confidence_view_counts_less():
    """Endzone keypoints six times noisier and reported at conf 0.1: the plain
    DLT splits the disagreement evenly, the weighted one leans on the sideline."""
    rng = np.random.default_rng(2)
    T, J = 200, 22
    tracks = _rig(T)
    X = _random_points(rng, T, J)
    obs = _obs(tracks, X, rng, sigma=(1.0, 6.0), conf=(0.9, 0.1))
    old = triangulate_joints_two_view(obs, tracks, TriangulationConfig(**LOOSE))
    new = triangulate_joints_two_view(obs, tracks, TriangulationConfig(**LOOSE, method="weighted",
                                                                       lr_swap_ratio=0.0))
    e_old = np.median(np.linalg.norm(old.joints3d - X, axis=-1))
    e_new = np.median(np.linalg.norm(new.joints3d - X, axis=-1))
    assert e_new < 0.85 * e_old, (e_old, e_new)


def test_point_behind_a_camera_is_rejected():
    T = 1
    tracks = _rig(T)
    fwd = tracks["endzone"].R[0][2]                     # endzone optical axis in world
    behind = END_EYE - 5.0 * fwd                        # 5 m behind the endzone lens
    X = np.stack([np.array([[0.5, 0.5, 1.0]]), behind[None]], axis=1)    # [1, 2, 3]
    obs = {cam: {"uv": _project(tr, X), "conf": np.full((1, 2), 0.9)} for cam, tr in tracks.items()}
    res = triangulate_joints_two_view(obs, tracks, TriangulationConfig(reproj_px_max=1e9, method="weighted"))
    assert res.valid[0, 0] and not res.valid[0, 1]
    assert np.isnan(res.joints3d[0, 1]).all()
    # the linear solve itself finds the point (projectively exact); the depth sign is what rejects it
    P = np.stack([tr.K[0] @ np.concatenate([tr.R[0], tr.t[0][:, None]], 1) for tr in tracks.values()])
    uv = np.stack([obs["sideline"]["uv"][0, 1], obs["endzone"]["uv"][0, 1]])[None]
    Xs, depth, _ = weighted_dlt(uv, np.full((1, 2), 0.9), P[None])
    assert np.allclose(Xs[0], behind, atol=1e-4)
    assert depth[0, 0] > 0 > depth[0, 1]


def test_injected_left_right_flip_is_found_and_fixed():
    rng = np.random.default_rng(3)
    T = 120
    tracks = _rig(T)
    X = _bodies(rng, T)
    obs = _obs(tracks, X, rng, sigma=(1.0, 1.0))
    flipped = rng.random(T) < 0.3
    perm = np.arange(22)
    for left, right in LR_PAIRS:
        perm[left], perm[right] = right, left
    for key in ("uv", "conf"):
        obs["endzone"][key][flipped] = obs["endzone"][key][flipped][:, perm]

    new = triangulate_joints_two_view(obs, tracks, WEIGHTED)
    assert (new.lr_swapped == flipped).all(), (np.flatnonzero(new.lr_swapped != flipped))
    assert new.valid[flipped].mean() > 0.95
    err_new = np.linalg.norm(new.joints3d - X, axis=-1)[flipped]
    assert np.nanmax(err_new) < 0.10                    # 1 px noise: a few cm
    # the plain DLT lets most flipped joints through its 20 px gate, between the limbs
    old = triangulate_joints_two_view(obs, tracks, TriangulationConfig())
    err_old = np.linalg.norm(old.joints3d - X, axis=-1)[flipped[:, None] & old.valid]
    assert np.percentile(err_old, 90) > 0.2
    # 0 turns the check off
    off = triangulate_joints_two_view(obs, tracks, TriangulationConfig(method="weighted", lr_swap_ratio=0.0))
    assert not off.lr_swapped.any()


def test_low_confidence_gate_still_applies():
    rng = np.random.default_rng(4)
    T, J = 3, 22
    tracks = _rig(T)
    X = _random_points(rng, T, J)
    obs = _obs(tracks, X, rng)
    obs["sideline"]["conf"][:, 5] = 0.1
    res = triangulate_joints_two_view(obs, tracks, TriangulationConfig(conf_min=0.3, method="weighted"))
    assert not res.valid[:, 5].any() and res.valid[:, 0].all()


def test_bad_config_fails_loudly():
    rng = np.random.default_rng(5)
    tracks = _rig(1)
    obs = _obs(tracks, _random_points(rng, 1, 22), rng)
    with pytest.raises(ValueError, match="method"):
        triangulate_joints_two_view(obs, tracks, TriangulationConfig(method="nope"))
    with pytest.raises(ValueError, match="lr_swap_ratio"):
        triangulate_joints_two_view(obs, tracks, TriangulationConfig(method="weighted", lr_swap_ratio=1.5))


def test_flip_with_one_side_missing_in_the_flipped_view_is_still_fixed():
    """keypoint_filter zeroes limbs that jump on a flipped frame, often one side
    only; the check compares mean error over whatever each labelling sees."""
    rng = np.random.default_rng(6)
    T = 60
    tracks = _rig(T)
    X = _bodies(rng, T)
    obs = _obs(tracks, X, rng, sigma=(1.0, 1.0))
    flipped = rng.random(T) < 0.3
    perm = np.arange(22)
    for left, right in LR_PAIRS:
        perm[left], perm[right] = right, left
    for key in ("uv", "conf"):
        obs["endzone"][key][flipped] = obs["endzone"][key][flipped][:, perm]
    rights = [right for _, right in LR_PAIRS]
    obs["endzone"]["conf"][np.ix_(flipped, rights)] = 0.0
    res = triangulate_joints_two_view(obs, tracks, WEIGHTED)
    assert (res.lr_swapped == flipped).all()
    err = np.linalg.norm(res.joints3d - X, axis=-1)[flipped[:, None] & res.valid]
    assert err.size > 0 and err.max() < 0.10
