"""Lens distortion threaded through every path that turns DETECTED pixels into 3D.

Detections (boxes, keypoints, the ball) are recorded pixels: the lens has bent
them. Each consumer below either undistorts them with the frame's (k1, k2)
before its pinhole maths or projects through the lens to compare. The tests
build two synthetic broadcast cameras with k1 near -0.08, draw detections
THROUGH the lens, and check three things per consumer:

* with the lens on the track, the 3D answer is exact (to the algorithm's float noise);
* the same detections read by a pinhole track (the code before lens handling)
  miss by more than a centimetre: the bug the change fixes;
* with no lens, the output is bit-identical to the pinhole maths it replaced.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack, constant_track
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
from nfl_gsplat.errors import CalibrationError
from nfl_gsplat.utils.geometry import (
    CameraIntrinsics,
    CameraPose,
    project_points,
    triangulate_two_views,
    undistort_uv,
)
from nfl_gsplat.utils.lens import LensModel

W, H = 1920, 1080
K1 = -0.08
T = 3
CM = 0.01

# Joints / ball positions on and above the field, spread to the frames' edges where the lens bends most.
POINTS = np.array([
    [-22.0, -12.0, 0.0], [21.0, -13.0, 0.0], [-28.0, 14.0, 1.0], [22.0, 16.0, 1.8],
    [0.0, 0.0, 0.9], [-15.0, 8.0, 0.08], [12.0, -10.0, 1.2],
])


def _track(eye, target, fov_deg, k1, *, zoom=(1.0, 1.0, 1.0)):
    """A CameraTrack whose focal changes per frame (``zoom``), so each frame has its own k1."""
    R, t = look_at(np.asarray(eye, float), np.asarray(target, float))
    K0 = intrinsics(W, H, fov_deg)
    h = 0.5 * math.hypot(W, H)
    lens = None if k1 is None else LensModel(lam1=k1 / (K0[0, 0] / h) ** 2)
    intr = CameraIntrinsics(fx=K0[0, 0], fy=K0[1, 1], cx=K0[0, 2], cy=K0[1, 2], width=W, height=H)
    tr = constant_track(intr, CameraPose(R=R, t=t), len(zoom), lens)
    K = tr.K.copy()
    for i, z in enumerate(zoom):
        K[i, 0, 0] *= z
        K[i, 1, 1] *= z
    return CameraTrack(K=K, R=tr.R, t=tr.t, conf=tr.conf, width=W, height=H, lens=lens)


def _pinhole(tr):
    """The same camera with its lens forgotten: how every consumer read it before lens handling."""
    return CameraTrack(K=tr.K, R=tr.R, t=tr.t, conf=tr.conf, width=tr.width, height=tr.height, lens=None)


ZOOM = (1.0, 1.03, 0.97)


@pytest.fixture(scope="module")
def cams():
    side = _track((0.0, -70.0, 25.0), (0.0, 0.0, 0.0), 45.0, K1, zoom=ZOOM)
    end = _track((-90.0, 0.0, 15.0), (-20.0, 0.0, 0.0), 40.0, K1, zoom=ZOOM)
    return {"sideline": side, "endzone": end}


def _recorded(tr, f, X):
    """What the lens records for world points X at frame f (the detections)."""
    intr, pose = tr.at(f)
    uv = project_points(np.asarray(X, float).reshape(-1, 3), intr.K(), pose.R, pose.t, intr.dist)
    assert np.isfinite(uv).all()
    assert (uv[:, 0] > 0).all() and (uv[:, 0] < W).all() and (uv[:, 1] > 0).all() and (uv[:, 1] < H).all()
    return uv


def test_the_synthetic_lens_is_a_broadcast_barrel_and_moves_the_detections(cams):
    for tr in cams.values():
        assert tr.has_distortion
        k = [tr.distortion(f)[0] for f in range(T)]
        assert abs(k[0] - K1) < 1e-12
        assert len(set(k)) == T                                   # follows each frame's zoom
        intr, pose = tr.at(0)
        shift = np.linalg.norm(_recorded(tr, 0, POINTS) - project_points(POINTS, intr.K(), pose.R, pose.t), axis=1)
        assert shift.max() > 1.0                                  # pixels: what the pinhole maths ignored


# ---------------------------------------------------------------- utils.geometry.triangulate_two_views (C27)

def _triangulate_loop(uv0, uv1, P0, P1):
    """The per-point loop triangulate_two_views was before it was batched."""
    out = np.zeros((len(uv0), 3))
    for i in range(len(uv0)):
        (u0, v0), (u1, v1) = uv0[i], uv1[i]
        A = np.stack([u0 * P0[2] - P0[0], v0 * P0[2] - P0[1], u1 * P1[2] - P1[0], v1 * P1[2] - P1[1]])
        X = np.linalg.svd(A)[2][-1]
        out[i] = X[:3] / X[3]
    return out


def test_batched_triangulation_equals_the_loop(cams):
    rng = np.random.default_rng(0)
    a, b = cams["sideline"], cams["endzone"]
    ia, pa = a.at(0)
    ib, pb = b.at(0)
    Pa, Pb = ia.K() @ pa.extrinsic_3x4(), ib.K() @ pb.extrinsic_3x4()
    X = np.column_stack([rng.uniform(-25, 20, 200), rng.uniform(-14, 14, 200), rng.uniform(0, 2, 200)])
    ua = project_points(X, ia.K(), pa.R, pa.t) + rng.normal(0, 2.0, (200, 2))
    ub = project_points(X, ib.K(), pb.R, pb.t) + rng.normal(0, 2.0, (200, 2))
    got = triangulate_two_views(ua, ub, Pa, Pb)
    assert np.allclose(got, _triangulate_loop(ua, ub, Pa, Pb), atol=1e-9, rtol=0)
    assert triangulate_two_views(np.zeros((0, 2)), np.zeros((0, 2)), Pa, Pb).shape == (0, 3)


# ---------------------------------------------------------------- pose.triangulate

def _joint_obs(cams):
    uv_a = np.stack([_recorded(cams["sideline"], f, POINTS) for f in range(T)])
    uv_b = np.stack([_recorded(cams["endzone"], f, POINTS) for f in range(T)])
    conf = np.ones(uv_a.shape[:2])
    return {"sideline": {"uv": uv_a, "conf": conf}, "endzone": {"uv": uv_b, "conf": conf}}


def test_joint_triangulation_undistorts_and_gates_in_recorded_pixels(cams):
    from nfl_gsplat.pose.triangulate import TriangulationConfig, triangulate_joints_two_view

    obs = _joint_obs(cams)
    cfg = TriangulationConfig(reproj_px_max=0.01, conf_min=0.3)
    res = triangulate_joints_two_view(obs, cams, cfg)
    assert res.valid.all()
    assert np.abs(res.joints3d - POINTS[None]).max() < 1e-6
    assert np.nanmax(res.reproj) < 1e-4

    # The same recorded pixels through pinhole cameras: off by centimetres, and the tight gate refuses them.
    old = triangulate_joints_two_view(obs, {c: _pinhole(t) for c, t in cams.items()},
                                      TriangulationConfig(reproj_px_max=np.inf, conf_min=0.3))
    assert np.linalg.norm(old.joints3d - POINTS[None], axis=-1).max() > CM
    assert not triangulate_joints_two_view(obs, {c: _pinhole(t) for c, t in cams.items()}, cfg).valid.all()


def test_joint_triangulation_without_a_lens_is_the_pinhole_maths(cams):
    from nfl_gsplat.pose.triangulate import TriangulationConfig, triangulate_joints_two_view

    pin = {c: _pinhole(t) for c, t in cams.items()}
    obs = _joint_obs(cams)
    res = triangulate_joints_two_view(obs, pin, TriangulationConfig(reproj_px_max=np.inf, conf_min=0.3))
    for f in range(T):
        ia, pa = pin["sideline"].at(f)
        ib, pb = pin["endzone"].at(f)
        ua, ub = obs["sideline"]["uv"][f], obs["endzone"]["uv"][f]
        X = triangulate_two_views(ua, ub, ia.K() @ pa.extrinsic_3x4(), ib.K() @ pb.extrinsic_3x4())
        assert np.array_equal(res.joints3d[f], X)
        assert np.array_equal(res.reproj[f, :, 0], np.linalg.norm(project_points(X, ia.K(), pa.R, pa.t) - ua, axis=-1))


# ---------------------------------------------------------------- ball.kalman_3d

def test_ball_triangulation_and_one_camera_residual_use_the_lens(cams):
    from nfl_gsplat.ball.kalman_3d import (BallKalmanConfig, _ray_residual_and_jacobian,
                                           _triangulate_ball_frame, run_kalman)

    ball = POINTS[[2, 3, 6]]
    dets = [{c: _recorded(cams[c], f, ball[f])[0] for c in cams} for f in range(T)]
    for f in range(T):
        X = _triangulate_ball_frame(dets[f]["sideline"], dets[f]["endzone"],
                                    cams["sideline"].at(f), cams["endzone"].at(f))
        assert np.abs(X - ball[f]).max() < 1e-6
        Xp = _triangulate_ball_frame(dets[f]["sideline"], dets[f]["endzone"],
                                     _pinhole(cams["sideline"]).at(f), _pinhole(cams["endzone"]).at(f))
        assert np.linalg.norm(Xp - ball[f]) > CM
        intr, pose = cams["sideline"].at(f)
        r, _H = _ray_residual_and_jacobian(dets[f]["sideline"], intr, pose, ball[f])
        assert np.abs(r).max() < 1e-6
        intr0, pose0 = _pinhole(cams["sideline"]).at(f)
        r0, _H = _ray_residual_and_jacobian(dets[f]["sideline"], intr0, pose0, ball[f])
        assert np.abs(r0).max() > 1.0
    xyz, visible = run_kalman(dets, cams, BallKalmanConfig())
    assert visible[0] and np.abs(xyz[0] - ball[0]).max() < 1e-6        # the filter starts on the triangulation


# ---------------------------------------------------------------- foot points to the turf

FEET = POINTS[POINTS[:, 2] == 0.0]


def _foot_rows(cams, cam):
    rows = []
    for f in range(T):
        for i, uv in enumerate(_recorded(cams[cam], f, FEET)):
            rows.append(dict(cam=cam, frame=f, track_id=i, foot_u=uv[0], foot_v=uv[1]))
    return pd.DataFrame(rows)


def test_cross_cam_reid_grounds_recorded_feet(cams):
    from nfl_gsplat.tracking.cross_cam_reid import project_foot_points_to_field

    df = _foot_rows(cams, "endzone")
    got = project_foot_points_to_field(df, cams)[["foot_x_m", "foot_y_m"]].to_numpy()
    truth = np.tile(FEET[:, :2], (T, 1))
    assert np.abs(got - truth).max() < 1e-6
    old = project_foot_points_to_field(df, {c: _pinhole(t) for c, t in cams.items()})[["foot_x_m", "foot_y_m"]]
    assert np.linalg.norm(old.to_numpy() - truth, axis=1).max() > CM


def test_identity_ground_tracks_grounds_recorded_feet(cams):
    from nfl_gsplat.identity.resolve import ground_tracks

    df = _foot_rows(cams, "sideline")
    positions, _by_frame = ground_tracks(cams["sideline"], df, "sideline")
    for i, xy in enumerate(FEET[:, :2]):
        got = np.array([p[1:] for p in positions[i]])
        assert np.abs(got - xy).max() < 1e-6
    old, _ = ground_tracks(_pinhole(cams["sideline"]), df, "sideline")
    assert max(np.linalg.norm(np.array([p[1:] for p in old[i]]) - xy, axis=1).max()
               for i, xy in enumerate(FEET[:, :2])) > CM


def test_ground_tracks_without_a_lens_is_unchanged(cams):
    from nfl_gsplat.identity.resolve import ground_tracks

    pin = _pinhole(cams["sideline"])
    df = _foot_rows(cams, "sideline")
    positions, _ = ground_tracks(pin, df, "sideline")
    for r in df.itertuples():                                  # the loop ground_tracks ran before
        intr, pose = pin.at(r.frame)
        centre = -pose.R.T @ pose.t
        ray = pose.R.T @ (np.linalg.inv(intr.K()) @ np.array([r.foot_u, r.foot_v, 1.0]))
        p = (centre - centre[2] / ray[2] * ray)[:2]
        assert (r.frame, p[0], p[1]) in positions[r.track_id]


def test_ground_point_and_placement_take_the_lens(cams):
    from nfl_gsplat.pose.place_on_field import ground_point, place_skeleton

    tr = cams["endzone"]
    for f in range(T):
        intr, pose = tr.at(f)
        uv = _recorded(tr, f, FEET)
        for p, xy in zip(uv, FEET):
            g = ground_point(p, intr.K(), pose.R, pose.t, intr.dist)
            assert np.abs(g - xy).max() < 1e-6
            assert np.linalg.norm(ground_point(p, intr.K(), pose.R, pose.t) - xy) > CM \
                or np.linalg.norm(p - project_points(xy[None], intr.K(), pose.R, pose.t)[0]) < 1.0
        joints = np.array([[0.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, -1.8, 0.0]])  # camera axes, +y down
        a = place_skeleton(joints, uv[0], intr.K(), pose.R, pose.t, dist=intr.dist)
        b = place_skeleton(joints, undistort_uv(uv[0], intr.K(), intr.dist), intr.K(), pose.R, pose.t)
        assert np.array_equal(a, b)
    intr, pose = tr.at(0)
    with pytest.raises(CalibrationError, match="fold-over"):
        ground_point((W * 40.0, H * 40.0), intr.K(), pose.R, pose.t, intr.dist)


def test_pair_tracks_grounds_recorded_box_feet(cams):
    from nfl_gsplat.tracking.pair_tracks import camera_placements

    tr = cams["sideline"]
    det = {f: np.array([[u - 20.0, v - 120.0, u + 20.0, v] for u, v in _recorded(tr, f, FEET)]) for f in range(T)}
    on_field = lambda g: np.isfinite(g).all(axis=1)                  # noqa: E731
    got, _ = camera_placements(det, tr, T, on_field=on_field)
    old, _ = camera_placements(det, _pinhole(tr), T, on_field=on_field)
    for f in range(T):
        assert np.abs(got[f] - FEET[:, :2]).max() < 1e-6
    assert max(np.linalg.norm(old[f] - FEET[:, :2], axis=1).max() for f in range(T)) > CM


# ---------------------------------------------------------------- keypoint rays (render)

def _kp_rows(cams, joints_xyz, joint_ids, pid=7, dx=0.0):
    rows = []
    for cam, tr in cams.items():
        for f in range(T):
            uv = _recorded(tr, f, joints_xyz)
            for j, p in zip(joint_ids, uv):
                rows.append(dict(cam=cam, frame=f, global_player_id=pid, joint=j, x=p[0] + dx, y=p[1], conf=0.9))
    return pd.DataFrame(rows)


def test_ankle_ground_undistorts_the_ankles(cams):
    from nfl_gsplat.render.play_timeline import ANKLE_Z_M, ankle_ground

    ankles = np.array([[-20.0, 11.0, ANKLE_Z_M], [-19.7, 11.2, ANKLE_Z_M]])
    kdf = _kp_rows(cams, ankles, [15, 16])
    got = ankle_ground(kdf, cams)
    old = ankle_ground(kdf, {c: _pinhole(t) for c, t in cams.items()})
    assert len(got) == 2 * T
    want = ankles[:, :2].mean(axis=0)
    assert max(np.abs(v - want).max() for v in got.values()) < 1e-6
    assert max(np.linalg.norm(v - want) for v in old.values()) > CM


def test_tri_hips_casts_undistorted_rays(cams):
    from nfl_gsplat.render import tri_hips as th

    hip = np.array([[-22.0, 12.0, 0.9]])
    kdf = pd.concat([_kp_rows(cams, hip, [11], dx=-3.0), _kp_rows(cams, hip, [12], dx=3.0)])
    got = th.triangulated_hips(kdf, cams)
    assert len(got) == T
    for xy, z, gap in got.values():
        assert np.abs(np.r_[xy, z] - hip[0]).max() < 1e-6 and gap < 1e-6
    old = th.triangulated_hips(kdf, {c: _pinhole(t) for c, t in cams.items()}, max_gap_m=np.inf)
    assert max(np.linalg.norm(np.r_[xy, z] - hip[0]) for xy, z, _g in old.values()) > CM


def test_inside_sideline_judges_the_recorded_frame(cams):
    from nfl_gsplat.render.endzone_only_rule import MARGIN_PX, _inside_sideline

    tr = cams["sideline"]
    intr, pose = tr.at(0)
    rec = np.array([W - MARGIN_PX - 2.0, H - MARGIN_PX - 2.0])          # just inside the recorded frame's corner
    pin = undistort_uv(rec, intr.K(), intr.dist)                         # the barrel put it here
    assert pin[0] > W - MARGIN_PX
    o = -pose.R.T @ pose.t
    d = pose.R.T @ (np.linalg.inv(intr.K()) @ np.r_[pin, 1.0])
    xy = (o - o[2] / d[2] * d)[:2]
    assert _inside_sideline(xy, tr, 0)
    assert not _inside_sideline(xy, _pinhole(tr), 0)


def test_mono_fit_projection_can_draw_recorded_pixels(cams):
    from nfl_gsplat.pose.fit_mono2d import project

    tr = cams["endzone"]
    intr, pose = tr.at(1)
    pix, z = project(intr.K(), pose.R, pose.t, POINTS, intr.dist)
    assert np.allclose(pix, _recorded(tr, 1, POINTS), atol=1e-9) and (z > 0).all()
    pix0, z0 = project(intr.K(), pose.R, pose.t, POINTS)
    assert np.array_equal(pix0, project(intr.K(), pose.R, pose.t, POINTS, None)[0])


def test_clip_offset_rays_undistort():
    from nfl_gsplat.pose.clip_offset import _rays

    K = intrinsics(W, H, 45.0)
    R, t = look_at(np.array([0.0, -70.0, 25.0]), np.zeros(3))
    X = POINTS
    uv = project_points(X, K, R, t, (K1, 0.0))
    C, d = _rays(K, R, t, uv, (K1, 0.0))
    want = (X - C) / np.linalg.norm(X - C, axis=1, keepdims=True)
    assert np.abs(d - want).max() < 1e-9
    C0, d0 = _rays(K, R, t, uv)
    assert np.abs(d0 - want).max() > 1e-5
