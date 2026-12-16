"""Estimating a clip's lens from the painted yard lines (calibration.lens_fit), on
synthetic broadcast frames drawn through a known distorted camera."""
from __future__ import annotations

import math

import cv2
import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from nfl_gsplat.calibration import lens_fit as lf
from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.calibration.field_features import YardLineSeg
from nfl_gsplat.calibration.field_landmarks import GOAL_LINE_X_M, HALF_WIDTH_M, YARD_LINE_SPACING_M
from nfl_gsplat.utils.lens import LensModel, undistort_pixels

W, H = 1280, 720
HALF_DIAG = 0.5 * math.hypot(W, H)
LINE_HALF_M = 0.06                    # a 4-inch yard line, a little wider for a 720p frame


def _look_at(c, target):
    z = target - c
    z = z / np.linalg.norm(z)
    x = np.cross(z, [0.0, 0.0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    return R, -R @ c


def _camera(f, centre=(5.0, -40.0, 15.0), target=(5.0, 2.0, 0.0)):
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    R, t = _look_at(np.asarray(centre, float), np.asarray(target, float))
    return K, R, t


def _render(K, R, t, k1, k2=0.0, *, seed=0, ss=2):
    """The field as the distorted camera records it: grass, white 5-yard lines."""
    rng = np.random.default_rng(seed)
    off = (np.arange(ss) + 0.5) / ss - 0.5
    u, v = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
    acc = np.zeros((H, W))
    C = -R.T @ t
    for du in off:
        for dv in off:
            uv = np.stack([u + du, v + dv], -1).reshape(-1, 2)
            p = undistort_pixels(uv, K, k1, k2)
            d = np.concatenate([(p - K[:2, 2]) / [K[0, 0], K[1, 1]], np.ones((len(p), 1))], 1) @ R
            s = -C[2] / d[:, 2]
            g = C[None, :2] + s[:, None] * d[:, :2]
            ok = np.isfinite(g).all(1) & (s > 0)
            x, y = g[:, 0], g[:, 1]
            near = np.round((x + GOAL_LINE_X_M) / YARD_LINE_SPACING_M) * YARD_LINE_SPACING_M - GOAL_LINE_X_M
            paint = ok & (np.abs(x - near) < LINE_HALF_M) & (np.abs(y) <= HALF_WIDTH_M) \
                & (np.abs(near) <= GOAL_LINE_X_M + 1e-6)
            acc += paint.reshape(H, W)
    acc /= ss * ss
    grass = 70.0 + rng.normal(0, 3.0, (H, W))
    img = grass * (1 - acc) + 225.0 * acc
    return np.repeat(np.clip(img, 0, 255).astype(np.uint8)[..., None], 3, axis=2)


def _nudge(R, deg=0.15):
    return Rotation.from_rotvec(np.radians([deg, -deg, 0.5 * deg])).as_matrix() @ R


@pytest.fixture(scope="module")
def wide_frame():
    K, R, t = _camera(800.0)
    lam = -0.05
    k1 = lam * (800.0 / HALF_DIAG) ** 2
    return K, R, t, lam, _render(K, R, t, k1)


def test_paint_sampler_finds_the_lines_to_a_fraction_of_a_pixel():
    K, R, t = _camera(800.0)
    img = _render(K, R, t, 0.0)
    groups = lf.sample_paint_lines(img, K, _nudge(R), t)
    assert len(groups) >= 8
    # pinhole frame: every group is already straight
    resid = np.concatenate([np.abs(lf._line_distances(g.points)) for g in groups])
    assert np.median(resid) < 0.2


def test_known_distortion_is_recovered(wide_frame):
    K, R, t, lam, img = wide_frame
    # the solve's pinhole camera is a little off, as it would be on bent lines
    groups = lf.sample_paint_lines(img, K, _nudge(R), t)
    assert len(groups) >= 8
    fit = lf.fit_lens(groups, W, H, zoom=False)
    assert fit.lens.lam1 == pytest.approx(lam, abs=0.004)
    assert fit.after_px < 0.5 * fit.before_px
    assert fit.f_stat > 100 and fit.corner_px > 30         # 0.05 of a 734 px half-diagonal
    assert lf.accept(fit)


def test_a_pinhole_clip_gets_no_lens():
    K, R, t = _camera(800.0)
    img = _render(K, R, t, 0.0, seed=3)
    fit = lf.fit_lens(lf.sample_paint_lines(img, K, _nudge(R), t), W, H)
    assert abs(fit.lens.lam1) < 0.004
    assert not lf.accept(fit)


def test_the_bend_in_pixels_does_not_depend_on_the_solved_focal(wide_frame):
    """lam is in half-diagonals: a 5 % zoom error in the solve leaves it unchanged."""
    K, R, t, lam, img = wide_frame
    groups = lf.sample_paint_lines(img, K, R, t)
    a = lf.fit_lens(groups, W, H).lens.lam1
    off = [lf.LineGroup(points=g.points, K=np.diag([840.0, 840.0, 1.0]) + np.array(
        [[0, 0, W / 2], [0, 0, H / 2], [0, 0, 0]])) for g in groups]
    b = lf.fit_lens(off, W, H).lens.lam1
    assert a == pytest.approx(b, abs=1e-6)


def test_a_zooming_clip_keeps_one_lens_in_pixels():
    lam = -0.04
    groups = []
    for f, seed in ((700.0, 1), (1000.0, 2)):
        K, R, t = _camera(f)
        img = _render(K, R, t, lam * (f / HALF_DIAG) ** 2, seed=seed)
        groups += lf.sample_paint_lines(img, K, _nudge(R), t)
    fit = lf.fit_lens(groups, W, H, zoom=True)
    assert fit.lens.lam_at(700.0) == pytest.approx(lam, abs=0.005)
    assert fit.lens.lam_at(1000.0) == pytest.approx(lam, abs=0.005)
    assert lf.accept(fit)


def test_players_boxes_are_skipped(wide_frame):
    K, R, t, _lam, img = wide_frame
    box = np.array([[0, 0, W, H / 2]])
    groups = lf.sample_paint_lines(img, K, R, t, player_boxes=box)
    assert all((g.points[:, 1] > H / 2).all() for g in groups)


def test_accept_needs_every_test():
    def fit(lam1=-0.05, before=2.0, after=0.5, f_stat=500.0, corner=50.0):
        return lf.LensFit(lens=LensModel(lam1=lam1), before_px=before, after_px=after, n_groups=5,
                          n_points=100, n_frames=1, f_stat=f_stat, corner_px=corner)
    assert lf.accept(fit())
    assert not lf.accept(fit(lam1=-lf.MAX_ABS_LAM))          # ran to its bound
    assert not lf.accept(fit(after=1.95))                    # not measurably straighter
    assert not lf.accept(fit(f_stat=3.0))                    # no better than noise
    assert not lf.accept(fit(corner=0.5))                    # too small to be worth it
    assert not lf.accept(fit(after=float("nan")))
    assert not lf.accept(fit(lam1=-0.16))                    # folds over inside the frame corner


def test_covers_frame_is_the_fold_over_at_the_corner():
    edge = -4.0 / 27.0                                       # lam2 = 0: folds exactly at the corner
    assert lf.covers_frame(LensModel(lam1=edge + 1e-3))
    assert not lf.covers_frame(LensModel(lam1=edge - 1e-3))
    assert lf.covers_frame(LensModel(lam1=0.2))              # pincushion never folds
    # the clip's widest focal length decides: lam1 -0.10 at f_ref, -0.17 at f_lo
    zoom = LensModel(lam1=-0.10, f_ref=1000.0, slope=-0.07 / np.log(0.5), f_lo=500.0, f_hi=2000.0)
    assert zoom.lam_at(500.0) < edge
    assert not lf.covers_frame(zoom)
    h = 0.5 * np.hypot(W, H)                                 # with f = h, OpenCV k1 equals lam1
    K = np.array([[h, 0.0, W / 2], [0.0, h, H / 2], [0.0, 0.0, 1.0]])
    corner = np.array([[W / 2 + 0.999 * h, H / 2]])
    assert np.isfinite(undistort_pixels(corner, K, edge + 1e-3, 0.0)).all()
    assert not np.isfinite(undistort_pixels(corner, K, edge - 1e-2, 0.0)).all()


def test_fit_lens_needs_lines():
    with pytest.raises(ValueError):
        lf.fit_lens([], W, H)


def test_undistort_segments():
    K, _R, _t = _camera(800.0)
    segs = [YardLineSeg((100.0, 50.0), (140.0, 650.0)), YardLineSeg((640.0, 100.0), (650.0, 600.0))]
    assert lf.undistort_segments(segs, K, None) == segs
    out = lf.undistort_segments(segs, K, (-0.06, 0.0))
    want = undistort_pixels(np.array([s.p0 for s in segs]), K, -0.06, 0.0)
    assert np.allclose([s.p0 for s in out], want)


def test_estimate_lens_and_refine_on_a_video(tmp_path, wide_frame):
    from nfl_gsplat.calibration import refine_paint as rp

    K, R, t, lam, img = wide_frame
    path = tmp_path / "clip.avi"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30, (W, H))
    vw.set(cv2.VIDEOWRITER_PROP_QUALITY, 100)
    for _ in range(3):
        vw.write(img)
    vw.release()
    Rn = _nudge(R)
    track = CameraTrack(K=np.repeat(K[None], 3, 0), R=np.repeat(Rn[None], 3, 0), t=np.repeat(t[None], 3, 0),
                        conf=np.ones(3), width=W, height=H)
    fit, ok = rp.estimate_lens(path, track, every=1, zoom=True, log=False)
    assert ok
    assert fit.lens.lam1 == pytest.approx(lam, abs=0.006)
    assert fit.lens.slope == 0.0                        # one focal length: no zoom term to see
    refined, _after = rp.refine_track(path, track, log_every=0, lens_model=fit.lens)
    assert refined.lens == fit.lens
    pin, _ = rp.refine_track(path, track, log_every=0)
    assert pin.lens is None
