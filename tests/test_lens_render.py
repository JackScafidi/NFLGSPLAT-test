"""Radial lens distortion through the paths that put 3-D on the film or read the film at 3-D points.

Each test builds a synthetic barrel-distorted camera (utils.lens, k1 about -0.18 at this
zoom, ~16 px of bend at the frame's edge), draws something known through it, and checks the
real function lands on it WITH the lens and misses WITHOUT it. A pinhole track (no lens) must
give exactly what it gave before lenses existed.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from nfl_gsplat.calibration.cameras_io import constant_track
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose, project_points
from nfl_gsplat.utils.lens import LensModel

W, H = 640, 360
LENS = LensModel(lam1=-0.08)
REPO = Path(__file__).resolve().parents[1]


def _camera():
    """A sideline-like camera 40 m out, 20 m up, looking at the field centre."""
    R, t = look_at(np.array([0.0, -40.0, 20.0]), np.array([0.0, 0.0, 0.0]))
    K = intrinsics(W, H, fov_deg=60.0)
    return K, R, t


def _track(lens=LENS, n=3):
    K, R, t = _camera()
    intr = CameraIntrinsics(fx=K[0, 0], fy=K[1, 1], cx=K[0, 2], cy=K[1, 2], width=W, height=H)
    return constant_track(intr, CameraPose(R=R, t=t), n, lens=lens)


def _dist():
    d = _track().distortion(0)
    assert d is not None and d[0] < -0.1                  # a real barrel, not a rounding error
    return d


def _edge_ground_point(K, R, t, dist, *, min_shift_px=8.0):
    """A ground point (z = 0) seen near the left edge, where the lens moves it at least ``min_shift_px``."""
    for u in (40.0, 60.0, 80.0):
        Kinv = np.linalg.inv(K)
        d = R.T @ (Kinv @ np.array([u, 0.6 * H, 1.0]))
        C = -R.T @ t
        X = C + (-C[2] / d[2]) * d
        uv_pin = project_points(X[None], K, R, t)[0]
        uv_film = project_points(X[None], K, R, t, dist)[0]
        if np.isfinite(uv_film).all() and np.linalg.norm(uv_film - uv_pin) >= min_shift_px:
            return X, uv_pin, uv_film
    raise AssertionError("fixture: no edge point bends enough")


# ---- build_transforms ------------------------------------------------------------------------------------

def _frames(tmp_path, n):
    d = tmp_path / "frames" / "sideline"
    d.mkdir(parents=True)
    paths = [d / f"r00_{i:06d}.png" for i in range(n)]
    for p in paths:
        p.write_bytes(b"")
    return {"sideline": [(i, p) for i, p in enumerate(paths)]}


def test_build_transforms_writes_per_frame_opencv_distortion_with_a_lens(tmp_path):
    from nfl_gsplat.field.build_transforms import build_transforms_json

    tr = _track()
    out = tmp_path / "transforms.json"
    build_transforms_json({"sideline": tr}, _frames(tmp_path, 3), out, seed_ply_name=None)
    meta = json.loads(out.read_text())
    assert meta["camera_model"] == "OPENCV"
    # nerfstudio's dataparser: any top-level distortion key fixes it for every frame, a top-level
    # fl_x every frame's focal. Neither may be there, or the per-frame values are ignored.
    for key in ("k1", "k2", "k3", "p1", "p2", "distortion_params", "fl_x", "fl_y", "cx", "cy"):
        assert key not in meta, key
    for i, fr in enumerate(meta["frames"]):
        k1, k2 = tr.distortion(i)
        assert fr["k1"] == pytest.approx(k1) and fr["k2"] == pytest.approx(k2)
        assert fr["p1"] == 0.0 and fr["p2"] == 0.0
        assert fr["fl_x"] == pytest.approx(float(tr.K[i][0, 0]))


def test_build_transforms_without_a_lens_is_the_old_file(tmp_path):
    from nfl_gsplat.field.build_transforms import build_transforms_json

    tr = _track(lens=None)
    out = tmp_path / "transforms.json"
    build_transforms_json({"sideline": tr}, _frames(tmp_path, 2), out, seed_ply_name=None)
    meta = json.loads(out.read_text())
    K = tr.K[0]
    assert {k: v for k, v in meta.items() if k != "frames"} == {
        "camera_model": "OPENCV", "w": W, "h": H, "fl_x": K[0, 0], "fl_y": K[1, 1], "cx": K[0, 2],
        "cy": K[1, 2], "k1": 0.0, "k2": 0.0, "p1": 0.0, "p2": 0.0}
    for fr in meta["frames"]:
        assert set(fr) == {"file_path", "transform_matrix", "fl_x", "fl_y", "cx", "cy", "w", "h", "camera"}


# ---- footage texture -------------------------------------------------------------------------------------

def _film_with_dot(uv, value=255):
    import cv2

    img = np.zeros((H, W, 3), np.uint8)
    cv2.circle(img, (int(round(uv[0])), int(round(uv[1]))), 2, (value, value, value), -1)
    return img


def _texel_of(X, res, extent):
    x_min, _x_max, _y_min, y_max = extent
    return int((y_max - X[1]) / res), int((X[0] - x_min) / res)        # (row, col)


def test_footage_texture_reads_the_film_pixel_the_lens_put_the_ground_on():
    from nfl_gsplat.field import footage_texture as ft
    from nfl_gsplat.field.procedural_field import texture_extent

    K, R, t = _camera()
    dist = _dist()
    X, _uv_pin, uv_film = _edge_ground_point(K, R, t, dist, min_shift_px=10.0)
    film = _film_with_dot(uv_film)
    res, extent = 0.1, texture_extent()
    want = np.array(_texel_of(X, res, extent))

    tex, valid = ft.warp_frame(film, K, R, t, res_m=res, extent=extent, dist=dist)
    lum = np.where(valid, tex.mean(-1), 0)
    got = np.array(np.unravel_index(np.argmax(lum), lum.shape))
    assert lum.max() > 200 and np.abs(got - want).max() <= 3, (got, want)

    tex0, valid0 = ft.warp_frame(film, K, R, t, res_m=res, extent=extent)   # the pinhole read misses it
    r0, c0 = want
    patch = np.where(valid0, tex0.mean(-1), 0)[r0 - 3:r0 + 4, c0 - 3:c0 + 4]
    assert patch.max() < 50


def test_footage_texture_recovers_the_field_through_the_lens():
    import cv2

    from nfl_gsplat.field import footage_texture as ft
    from nfl_gsplat.field.procedural_field import render_field_texture, texture_extent
    from nfl_gsplat.utils.lens import remap_tables

    res, extent = 0.5, texture_extent()
    field = render_field_texture(res)
    K, R, t = _camera()
    dist = _dist()
    M = ft.ground_homography(K, R, t) @ ft.texel_to_ground(res, extent)
    pin = cv2.warpPerspective(field, M, (W, H), flags=cv2.INTER_LINEAR)
    # the film: the pinhole image bent by the lens, through utils.lens's own remap tables
    mx, my = remap_tables(K, dist[0], dist[1], W, H, to="film")
    film = cv2.remap(pin, mx, my, cv2.INTER_LINEAR)
    errs = {}
    for name, d in (("lens", dist), ("pinhole", None)):
        tex, valid = ft.warp_frame(film, K, R, t, res_m=res, extent=extent, dist=d)
        # compare away from the frame's edge, where the pinhole image itself had content
        keep = valid & (cv2.erode(valid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        errs[name] = float(np.abs(tex[keep].astype(float) - field[keep].astype(float)).mean())
    assert errs["lens"] < 12.0, errs
    assert errs["pinhole"] > 1.5 * errs["lens"], errs


def test_footage_texture_without_a_lens_is_unchanged():
    from nfl_gsplat.field import footage_texture as ft
    from nfl_gsplat.field.procedural_field import render_field_texture, texture_extent

    K, R, t = _camera()
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (H, W, 3), dtype=np.uint8)
    boxes = [(100, 100, 140, 180)]
    base = ft.warp_frame(img, K, R, t, res_m=0.5, extent=texture_extent(), boxes=boxes)
    for d in (None, (0.0, 0.0)):
        again = ft.warp_frame(img, K, R, t, res_m=0.5, extent=texture_extent(), boxes=boxes, dist=d)
        assert np.array_equal(base[0], again[0]) and np.array_equal(base[1], again[1])
    assert render_field_texture(0.5).shape == base[0].shape


def test_footage_texture_passes_each_frames_lens(monkeypatch):
    import cv2

    from nfl_gsplat.field import footage_texture as ft

    K, R, t = _camera()
    tr = _track(n=4)
    seen = []

    class FakeCap:
        def __init__(self, _path):
            self.n = 4

        def get(self, prop):
            return self.n if prop == cv2.CAP_PROP_FRAME_COUNT else 0

        def set(self, *_a):
            return True

        def read(self):
            return True, np.zeros((H, W, 3), np.uint8)

        def release(self):
            pass

    def fake_warp(img, K_, R_, t_, **kw):
        seen.append(kw["dist"])
        return np.zeros((2, 2, 3), np.uint8), np.ones((2, 2), bool)

    monkeypatch.setattr(cv2, "VideoCapture", FakeCap)
    monkeypatch.setattr(ft, "warp_frame", fake_warp)
    ft.footage_texture({"sideline": "clip.mp4"}, {"sideline": tr}, res_m=0.5, stride=2, min_count=1)
    assert seen == [tr.distortion(0), tr.distortion(2)]


# ---- the splatter -----------------------------------------------------------------------------------------

def _one_gaussian(X, *, sigma_m=0.05, colour=(1.0, 1.0, 1.0)):
    from nfl_gsplat.compositing import splat_torch as st
    from nfl_gsplat.compositing.merge_ply import batch_from_arrays

    sh = np.zeros((1, 3, 1), np.float32)
    sh[0, :, 0] = (np.asarray(colour, np.float32) - 0.5) / st.SH_C0
    batch = batch_from_arrays(np.asarray(X, np.float32).reshape(1, 3), np.array([[1, 0, 0, 0]], np.float32),
                              np.full((1, 3), np.log(sigma_m), np.float32), np.array([8.0], np.float32), sh)
    return st.SceneParams.from_batch(batch)


def _centroid(img):
    w = img[..., 0].numpy()
    v, u = np.mgrid[0:w.shape[0], 0:w.shape[1]]
    return np.array([(w * u).sum() / w.sum(), (w * v).sum() / w.sum()])


def test_splat_render_lands_where_the_lens_puts_the_point():
    pytest.importorskip("torch")
    from nfl_gsplat.compositing import splat_torch as st

    K, R, t = _camera()
    dist = _dist()
    X, uv_pin, uv_film = _edge_ground_point(K, R, t, dist)
    X = X + np.array([0.0, 0.0, 0.3])
    uv_pin = project_points(X[None], K, R, t)[0]
    uv_film = project_points(X[None], K, R, t, dist)[0]
    scene = _one_gaussian(X)
    lens = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0), dist=dist)
    pin = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0))
    assert np.linalg.norm(_centroid(lens) - uv_film) < 0.3
    assert np.linalg.norm(_centroid(pin) - uv_pin) < 0.3
    assert np.linalg.norm(uv_film - uv_pin) > 8.0


def test_splat_covariance_follows_the_lens_jacobian():
    torch = pytest.importorskip("torch")
    from nfl_gsplat.compositing import splat_torch as st

    K, R, t = _camera()
    dist = _dist()
    X, _, _ = _edge_ground_point(K, R, t, dist)
    scene = _one_gaussian(X + np.array([0.0, 0.0, 0.3]), sigma_m=0.2)
    means, cov, depth = st.project(scene, K, R, t, dist)
    Xw = scene.xyz.double().numpy()[0]
    eps = 1e-5
    J = np.stack([(project_points((Xw + eps * e)[None], K, R, t, dist)[0]
                   - project_points((Xw - eps * e)[None], K, R, t, dist)[0]) / (2 * eps) for e in np.eye(3)], 1)
    Sigma = st.covariance3d(scene)[0].double().numpy()
    want = J @ Sigma @ J.T + st.PIXEL_EPS * np.eye(2)
    assert np.allclose(cov[0].double().numpy(), want, rtol=1e-3, atol=1e-3)
    assert np.allclose(means[0].double().numpy(), project_points(Xw[None], K, R, t, dist)[0], atol=1e-2)
    assert float(depth[0]) > 0
    assert torch.equal(st.project(scene, K, R, t, None)[1], st.project(scene, K, R, t)[1])


def test_splat_culls_a_gaussian_past_the_lens_fold_over():
    pytest.importorskip("torch")
    from nfl_gsplat.compositing import splat_torch as st
    from nfl_gsplat.utils.lens import max_valid_r2

    K, R, t = _camera()
    dist = _dist()
    lim = max_valid_r2(*dist)
    # a point in front of the camera at normalised radius 1.3x the fold-over radius
    x = 1.3 * np.sqrt(lim)
    Xc = np.array([x * 10.0, 0.0, 10.0])
    X = R.T @ (Xc - t)
    scene = _one_gaussian(X)
    _, _, depth = st.project(scene, K, R, t, dist)
    assert float(depth[0]) < 0                              # culled
    img = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0), dist=dist)
    assert float(img.max()) == 0.0


# ---- appearance sampling ----------------------------------------------------------------------------------

def _facing_triangle(X, R, t, size=0.02):
    """A tiny triangle at ``X`` whose normal points at the camera."""
    C = -R.T @ t
    n = (C - X) / np.linalg.norm(C - X)
    a = np.cross(n, [0.0, 0.0, 1.0])
    a /= np.linalg.norm(a)
    b = np.cross(n, a)
    v = np.stack([X, X + size * a, X + size * b])
    f = np.array([[0, 1, 2]])
    from nfl_gsplat.compositing.mesh_to_gaussians import vertex_normals

    if (vertex_normals(v, f) @ n).mean() < 0:
        f = f[:, ::-1].copy()
    return v, f


def test_vertex_colours_read_the_film_pixel_the_lens_put_the_vertex_on():
    from nfl_gsplat.compositing.appearance import project, vertex_colours_from_view

    K, R, t = _camera()
    dist = _dist()
    X, _uv_pin, uv_film = _edge_ground_point(K, R, t, dist)
    X = X + np.array([0.0, 0.0, 0.5])
    uv_film = project_points(X[None], K, R, t, dist)[0]
    v, f = _facing_triangle(X, R, t)
    img = np.zeros((H, W, 3), np.uint8)
    img[..., 0] = 255                                       # red film ...
    import cv2

    cv2.circle(img, (int(round(uv_film[0])), int(round(uv_film[1]))), 4, (0, 0, 255), -1)   # ... a blue dot
    lens = vertex_colours_from_view(v, f, K, R, t, img, dist=dist)
    pin = vertex_colours_from_view(v, f, K, R, t, img)
    assert np.isfinite(lens).all() and (lens[:, 2] > 0.9).all() and (lens[:, 0] < 0.1).all()
    assert (pin[:, 0] > 0.9).all()
    uv, _ = project(v, K, R, t, dist)
    assert np.allclose(uv, project_points(v, K, R, t, dist))
    assert np.array_equal(project(v, K, R, t, None)[0], project(v, K, R, t)[0])


def test_fit_appearance_projects_through_the_lens():
    torch = pytest.importorskip("torch")
    from nfl_gsplat.compositing import fit_appearance as fa
    from nfl_gsplat.compositing import splat_torch as st
    from nfl_gsplat.compositing.mesh_to_gaussians import mesh_to_gaussians

    K, R, t = _camera()
    dist = _dist()
    X, _, _ = _edge_ground_point(K, R, t, dist)
    v, f = _facing_triangle(X + np.array([0.0, 0.0, 0.5]), R, t, size=0.3)
    ob = fa.FrameObs(image=np.zeros((H, W, 3), np.float32), K=K, R=R, t=t, vertices=v, dist=dist)
    x0, y0, w, h = fa.crop_for(ob, margin_px=2)
    uv = project_points(v, K, R, t, dist)
    assert (uv[:, 0] >= x0).all() and (uv[:, 0] < x0 + w).all() and (uv[:, 1] >= y0).all() and (uv[:, 1] < y0 + h).all()
    assert fa.seen_vertices(f, [ob]).all()

    # a body rendered through the lens is the target; the fit, rendering through the same lens, recovers its colour
    truth = np.tile(np.array([[0.9, 0.1, 0.1]]), (len(v), 1))
    scene = st.SceneParams.from_batch(mesh_to_gaussians(v, f, colour=truth))
    target = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.1, 0.4, 0.1), dist=dist).numpy()
    cfg = fa.FitConfig(iters=60, lr=0.05, translation=False, tv_weight=0.0, colour_prior=0.0, turf_dist=0.0,
                       log_every=0)
    grey = np.full((len(v), 3), 0.5, np.float32)
    fit, hist = fa.fit_body(grey, f, [fa.FrameObs(image=target, K=K, R=R, t=t, vertices=v, dist=dist)], cfg)
    assert hist["loss"][-1] < 0.5 * hist["loss"][0]
    assert np.abs(fit.colour.numpy() - truth).mean() < 0.15
    assert torch.is_tensor(fit.colour)


# ---- the backdrop -----------------------------------------------------------------------------------------

def test_sky_backdrop_casts_each_film_pixels_lens_ray(monkeypatch):
    from nfl_gsplat.render import sky
    from nfl_gsplat.utils.lens import undistort_pixels

    monkeypatch.setattr(sky, "STANDS_MODE", "flat")
    monkeypatch.setattr(sky, "SOFTEN_PX", 0.0)
    K, R, t = _camera()
    dist = _dist()
    film = sky.backdrop(K, R, t, W, H, dist=dist)
    pin = sky.backdrop(K, R, t, W, H)
    assert np.array_equal(pin, sky.backdrop(K, R, t, W, H, dist=(0.0, 0.0)))
    # a 1x1 pinhole image whose one pixel centre casts the undistorted ray of the film pixel
    rng = np.random.default_rng(1)
    checked = 0
    for _ in range(60):
        u, v = int(rng.integers(0, W)), int(rng.integers(0, H))
        q = undistort_pixels(np.array([u + 0.5, v + 0.5]), K, *dist)
        ray = R.T @ np.linalg.inv(K) @ np.array([q[0], q[1], 1.0])
        if ray[2] > -1e-3:
            continue                                      # sky: its gradient depends on the image height
        K1 = K.copy()
        K1[0, 2] -= q[0] - 0.5
        K1[1, 2] -= q[1] - 0.5
        assert np.allclose(sky.backdrop(K1, R, t, 1, 1)[0, 0], film[v, u], atol=1e-6), (u, v)
        checked += 1
    assert checked >= 30
    assert not np.array_equal(film, pin)


# ---- overlays that draw projected points on the film ------------------------------------------------------

def _load_script(name):
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), REPO / "scripts" / name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_overlay_projects_through_the_lens():
    pytest.importorskip("torch")
    pytest.importorskip("pandas")
    mod = _load_script("05q_overlay_footage.py")
    K, R, t = _camera()
    X = np.array([[10.0, 5.0, 1.0], [-20.0, -3.0, 0.0], [0.0, 0.0, 2.0]])
    lens_tr, pin_tr = _track(), _track(lens=None)
    uv, depth = mod.project(lens_tr, 1, X)
    assert np.allclose(uv, project_points(X, K, R, t, lens_tr.distortion(1)))
    uv0, depth0 = mod.project(pin_tr, 1, X)
    p = (K @ (R @ X.T + t[:, None])).T
    assert np.array_equal(uv0, p[:, :2] / p[:, 2:3]) and np.array_equal(depth0, depth)


def test_endzone_only_inside_test_uses_the_film_edge():
    from nfl_gsplat.render.endzone_only_rule import _inside_sideline

    K, R, t = _camera()
    lens_tr = _track()
    pin_tr = _track(lens=None)
    dist = lens_tr.distortion(0)
    # a ground point just inside the pinhole frame's left margin: the barrel pulls it further in
    hits = 0
    for u in np.linspace(5.0, 40.0, 36):
        d = R.T @ (np.linalg.inv(K) @ np.array([u, 0.6 * H, 1.0]))
        C = -R.T @ t
        X = C + (-C[2] / d[2]) * d
        film_u = project_points(X[None], K, R, t, dist)[0, 0]
        a = _inside_sideline(X[:2], lens_tr, 0, margin=20.0)
        b = _inside_sideline(X[:2], pin_tr, 0, margin=20.0)
        assert a == bool(20.0 <= film_u <= W - 20.0)
        assert b == bool(20.0 <= u <= W - 20.0) or abs(u - 20.0) < 1e-6
        hits += int(a and not b)
    assert hits > 0
