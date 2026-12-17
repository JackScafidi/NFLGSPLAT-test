"""Radial lens distortion in the camera model (utils.lens, utils.geometry, cameras_io)."""
from __future__ import annotations

import math

import cv2
import numpy as np
import pytest

from nfl_gsplat.calibration.cameras_io import (CameraTrack, LENS_JSON, load_camera_track,
                                               read_lens_json, write_camera_track, write_lens_json)
from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils import lens as L
from nfl_gsplat.utils.geometry import (CameraIntrinsics, backproject_ray, project_points,
                                       project_to_plane_z0, reprojection_rms, undistort_uv)

W, H = 1920, 1080
K = np.array([[1400.0, 0, 960.0], [0, 1400.0, 540.0], [0, 0, 1]])
# A sideline camera 40 m up the stand looking down at the field.
C = np.array([0.0, -60.0, 30.0])


def _look_at(c, target):
    z = target - c
    z /= np.linalg.norm(z)
    x = np.cross(z, [0.0, 0.0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    return R, -R @ c


R0, T0 = _look_at(C, np.array([0.0, 0.0, 0.0]))


def _grid_px(n=15, margin=5):
    u, v = np.meshgrid(np.linspace(margin, W - margin, n), np.linspace(margin, H - margin, n))
    return np.stack([u.ravel(), v.ravel()], 1)


@pytest.mark.parametrize("k1,k2", [(-0.08, 0.0), (0.06, 0.0), (-0.12, 0.03), (0.05, -0.01)])
def test_pixels_round_trip(k1, k2):
    uv = _grid_px()
    back = L.distort_pixels(L.undistort_pixels(uv, K, k1, k2), K, k1, k2)
    assert np.nanmax(np.abs(back - uv)) < 1e-6
    uvu = _grid_px()
    again = L.undistort_pixels(L.distort_pixels(uvu, K, k1, k2), K, k1, k2)
    assert np.nanmax(np.abs(again - uvu)) < 1e-6


@pytest.mark.parametrize("k1,k2", [(-0.1, 0.0), (0.07, 0.02)])
def test_matches_opencv(k1, k2):
    pts = np.random.default_rng(0).uniform([-30, -25, 0], [30, 25, 2], size=(200, 3))
    ours = project_points(pts, K, R0, T0, dist=(k1, k2))
    rvec, _ = cv2.Rodrigues(R0)
    cv, _ = cv2.projectPoints(pts, rvec, T0, K, np.array([k1, k2, 0.0, 0.0]))
    assert np.allclose(ours, cv.reshape(-1, 2), atol=1e-6)
    crit = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 100, 1e-14)
    und = cv2.undistortPointsIter(ours.reshape(-1, 1, 2), K, np.array([k1, k2, 0.0, 0.0]), None, K, crit)
    assert np.allclose(undistort_uv(ours, K, (k1, k2)), und.reshape(-1, 2), atol=1e-4)


def test_zero_distortion_is_the_pinhole_path():
    pts = np.random.default_rng(1).uniform(-20, 20, size=(50, 3))
    assert np.array_equal(project_points(pts, K, R0, T0), project_points(pts, K, R0, T0, dist=(0.0, 0.0)))
    assert np.array_equal(project_points(pts, K, R0, T0), project_points(pts, K, R0, T0, dist=None))
    uv = _grid_px()
    assert np.array_equal(undistort_uv(uv, K, None), uv)


def test_barrel_fold_over_is_nan_not_a_phantom_point():
    k1 = -0.3                                   # monotone only to r^2 = 1/0.9
    lim = L.max_valid_r2(k1)
    assert lim == pytest.approx(1 / 0.9)
    xy = np.array([[0.5, 0.0], [math.sqrt(lim) * 1.5, 0.0]])
    d = L.distort_normalized(xy, k1)
    assert np.isfinite(d[0]).all() and np.isnan(d[1]).all()
    # a distorted radius beyond the lens's largest recorded radius has no source
    rd_max = math.sqrt(lim) * (1 + k1 * lim)
    u = L.undistort_normalized(np.array([[rd_max * 1.01, 0.0], [rd_max * 0.9, 0.0]]), k1)
    assert np.isnan(u[0]).all() and np.isfinite(u[1]).all()


def test_max_valid_r2_with_k2():
    k1, k2 = -0.2, 0.01
    s = L.max_valid_r2(k1, k2)
    assert 1 + 3 * k1 * s + 5 * k2 * s * s == pytest.approx(0.0, abs=1e-9)
    assert L.max_valid_r2(0.1, 0.0) == math.inf
    assert L.max_valid_r2(0.1, 0.01) == math.inf


def test_ray_and_ground_round_trip_with_distortion():
    dist = (-0.09, 0.01)
    ground = np.array([[12.0, 8.0, 0.0], [-25.0, -10.0, 0.0], [0.5, 20.0, 0.0]])
    uv = project_points(ground, K, R0, T0, dist=dist)
    for p, q in zip(ground, uv):
        o, d = backproject_ray(q, K, R0, T0, dist=dist)
        miss = np.linalg.norm(np.cross(p - o, d))
        assert miss < 1e-6
        assert np.allclose(project_to_plane_z0(q, K, R0, T0, dist=dist), p[:2], atol=1e-6)
    # ignoring the lens puts the edge point on the wrong spot on the grass
    far = project_to_plane_z0(uv[1], K, R0, T0)
    assert np.linalg.norm(far - ground[1, :2]) > 0.1
    assert reprojection_rms(ground, uv, K, R0, T0, dist=dist) < 1e-6


def test_lens_model_follows_zoom():
    lm = L.LensModel(lam1=-0.05)
    h = 0.5 * math.hypot(W, H)
    k1a, _ = lm.k(1400.0, W, H)
    k1b, _ = lm.k(2800.0, W, H)
    assert k1a == pytest.approx(-0.05 * (1400 / h) ** 2)
    assert k1b == pytest.approx(4 * k1a)                    # same pixel bend at twice the focal
    # the same pixel at the image corner moves the same number of pixels at either zoom
    corner = np.array([[W - 1.0, H - 1.0]])
    for f in (1400.0, 2800.0):
        Kf = K.copy()
        Kf[0, 0] = Kf[1, 1] = f
        k1, k2 = lm.k(f, W, H)
        shift = np.linalg.norm(L.distort_pixels(corner, Kf, k1, k2) - corner)
        assert shift == pytest.approx(abs(0.05) * h, rel=0.03)
    zoom = L.LensModel(lam1=-0.05, f_ref=1400.0, slope=0.04, f_lo=1000.0, f_hi=3000.0)
    assert zoom.lam_at(1400.0) == pytest.approx(-0.05)
    assert zoom.lam_at(9000.0) == pytest.approx(zoom.lam_at(3000.0))        # no extrapolation
    assert L.LensModel.from_array(zoom.to_array()) == zoom
    assert L.LensModel.from_dict(zoom.to_dict()) == zoom
    assert L.LensModel.from_dict(lm.to_dict()) == lm


def test_remap_tables_move_a_render_into_film_geometry():
    k1, k2 = -0.1, 0.0
    img = np.zeros((H, W), np.float32)
    p = np.array([1700.0, 950.0])                           # a pinhole render's pixel
    img[int(p[1]) - 2:int(p[1]) + 3, int(p[0]) - 2:int(p[0]) + 3] = 1.0
    mx, my = L.remap_tables(K, k1, k2, W, H, to="film")
    film = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderValue=0)
    ys, xs = np.nonzero(film > 0.5)
    got = np.array([xs.mean(), ys.mean()])
    want = L.distort_pixels(p[None], K, k1, k2)[0]
    assert np.linalg.norm(got - want) < 1.0
    with pytest.raises(ValueError):
        L.remap_tables(K, k1, k2, W, H, to="sideways")


def _track(n=5, lens=None):
    Ks = np.repeat(K[None], n, 0)
    Ks[:, 0, 0] = Ks[:, 1, 1] = np.linspace(1400, 2000, n)
    return CameraTrack(K=Ks, R=np.repeat(R0[None], n, 0), t=np.repeat(T0[None], n, 0),
                       conf=np.ones(n), width=W, height=H, lens=lens)


def test_track_distortion_per_frame_and_at():
    lens = L.LensModel(lam1=-0.04)
    tr = _track(lens=lens)
    assert tr.has_distortion
    d = tr.dist
    assert d.shape == (5, 2)
    assert d[-1, 0] == pytest.approx(lens.k(2000.0, W, H)[0])
    intr, _ = tr.at_clamped(99)                                   # clamped like the pose
    assert (intr.k1, intr.k2) == pytest.approx(tr.distortion(4))
    assert intr.dist == pytest.approx(tr.distortion(4))
    pin = _track()
    assert not pin.has_distortion and pin.distortion(0) is None
    assert np.array_equal(pin.dist, np.zeros((5, 2)))
    assert pin.at(0)[0].dist is None
    assert CameraIntrinsics(1.0, 1.0, 0.0, 0.0, 1, 1).dist is None


def test_npz_round_trip_and_old_files_load(tmp_path):
    lens = L.LensModel(lam1=-0.04, lam2=0.002, f_ref=1600.0, slope=0.01, f_lo=1400.0, f_hi=2000.0)
    p = write_camera_track(tmp_path / "a" / "cameras.npz", {"sideline": _track(lens=lens),
                                                            "endzone": _track()}, fps=59.94)
    got = load_camera_track(p)
    assert got["sideline"].lens == lens
    assert got["endzone"].lens is None
    keys = set(np.load(p).files)
    assert "sideline_lens" in keys and "endzone_lens" not in keys


def test_lens_json_is_applied_and_survives_a_pinhole_rewrite(tmp_path):
    lens = L.LensModel(lam1=-0.03)
    # a stage that rebuilds cameras.npz from a pinhole solve (08b) writes no lens ...
    p = write_camera_track(tmp_path / "cameras.npz", {"sideline": _track()}, fps=59.94)
    write_lens_json(tmp_path, {"sideline": lens})
    assert read_lens_json(tmp_path) == {"sideline": lens}
    # ... and the clip's lens still reaches every reader
    assert load_camera_track(p)["sideline"].lens == lens
    # a lens in the npz that disagrees with lens.json is a stop, not a silent pick
    write_camera_track(p, {"sideline": _track(lens=L.LensModel(lam1=-0.05))}, fps=59.94)
    with pytest.raises(SetupError, match=LENS_JSON):
        load_camera_track(p)
    (tmp_path / LENS_JSON).write_text("{not json")
    with pytest.raises(SetupError, match="unreadable"):
        read_lens_json(tmp_path)
    assert read_lens_json(tmp_path / "nowhere") == {}
