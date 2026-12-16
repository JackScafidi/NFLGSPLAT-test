"""render.ground_plane: the field as a filtered texture through the ground homography."""
import argparse

import numpy as np
import pytest

from nfl_gsplat.compositing.appearance import project
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
from nfl_gsplat.errors import SetupError
from nfl_gsplat.render.ground_plane import GroundTexture, linear_to_srgb

RES = 0.05
_REAL_PARSE = argparse.ArgumentParser.parse_args


def _patch(h, w, res=RES, x_min=-5.0, y_max=5.0):
    """The extent of an ``h x w`` texel patch with its top-left corner at ``(x_min, y_max)``."""
    return (x_min, x_min + w * res, y_max - h * res, y_max)


def _const(h, w, bgr):
    tex = np.empty((h, w, 3), np.uint8)
    tex[:] = bgr
    return tex


def _top_down(centre, height, width=320, img_h=240, fov=60.0):
    R, t = look_at(np.array([centre[0], centre[1] + 1e-3, height]), np.array([centre[0], centre[1], 0.0]))
    return intrinsics(width, img_h, fov_deg=fov), R, t


@pytest.mark.parametrize("linear", [True, False])
def test_constant_texture_renders_constant_where_covered(linear):
    h, w = 200, 200
    bgr = (62, 122, 58)
    gt = GroundTexture(_const(h, w, bgr), RES, _patch(h, w), linear=linear)
    # close and oblique: texels span many pixels near the bottom and fewer than one at the far edge
    K = intrinsics(320, 240, fov_deg=70.0)
    R, t = look_at(np.array([-5.0 + 5.0, 5.0 - 9.0, 1.5]), np.array([0.0, 0.0, 0.0]))
    rgb, cov = gt.render(K, R, t, 320, 240)
    full = cov >= 1.0
    assert full.sum() > 5000
    want = np.array(bgr[::-1], np.float32) / 255.0
    assert np.abs(rgb[full] - want).max() < 1.0 / 255.0
    assert np.all(rgb[cov == 0] == 0)


def test_splat_field_shows_a_lattice_the_texture_does_not():
    """The contrast: the same constant texture as procedural_field.texture_to_gaussians splats through the
    repo's splatter leaks the background between texel centres when a texel spans many pixels."""
    from nfl_gsplat.compositing import splat_torch as st
    from nfl_gsplat.compositing.merge_ply import batch_from_arrays
    from nfl_gsplat.field.procedural_field import texture_extent, texture_to_gaussians

    res = 0.12
    h = w = 30
    bgr = (62, 122, 58)
    tex = _const(h, w, bgr)
    x_min, _, _, y_max = texture_extent()
    xyz, rot, scale, opac, dc = texture_to_gaussians(tex, res)       # the patch at (x_min, y_max)
    sp = st.SceneParams.from_batch(batch_from_arrays(xyz, rot, scale, opac, dc[:, :, None]))
    centre = (x_min + 0.5 * w * res, y_max - 0.5 * h * res)
    K, R, t = _top_down(centre, 3.0, 160, 120, fov=60.0)              # a 0.12 m texel is ~5.5 px
    bg = np.array([0.06, 0.06, 0.08], np.float32)
    splat = st.render(sp, K, R, t, crop=(0, 0, 160, 120), background=tuple(bg)).numpy()
    want = np.array(bgr[::-1], np.float32) / 255.0
    dev_splat = np.abs(splat - want).max()

    gt = GroundTexture(tex, res, (x_min, x_min + w * res, y_max - h * res, y_max))
    rgb, cov = gt.render(K, R, t, 160, 120)
    assert cov.min() == 1.0                                           # the patch fills the view
    dev_tex = np.abs(rgb - want).max()
    assert dev_tex < 1.0 / 255.0
    # the splats: the background shows through between centres (measured 0.059 here, 15 levels of 255)
    assert dev_splat > 10.0 / 255.0
    assert dev_splat > 20 * dev_tex


def test_yard_line_lands_where_the_camera_projects_it():
    h, w = 400, 600
    c = 300                                             # the line is texel column c, 3 texels wide
    tex = _const(h, w, (40, 40, 40))
    tex[:, c - 1:c + 2] = 255
    ext = _patch(h, w)
    x_line = ext[0] + (c + 0.5) * RES                  # texel centres: x_min + (col + 0.5) res
    gt = GroundTexture(tex, RES, ext, linear=False)
    K = np.array([[900.0, 0.0, 319.5], [0.0, 900.0, 239.5], [0.0, 0.0, 1.0]])
    R, t = look_at(np.array([x_line - 6.0, -22.0, 9.0]), np.array([x_line + 1.0, -5.0, 0.0]))
    rgb, cov = gt.render(K, R, t, 640, 480)
    lum = rgb.mean(axis=2) - 40 / 255.0
    ends = np.array([[x_line, ext[2], 0.0], [x_line, ext[3], 0.0]])
    uv, depth = project(ends, K, R, t)
    assert np.all(depth > 0)
    (u0, v0), (u1, v1) = uv
    checked = 0
    for row in range(40, 470, 30):
        if not np.all(cov[row] == 1.0):
            continue
        u_true = u0 + (u1 - u0) * (row - v0) / (v1 - v0)
        cols = np.arange(int(u_true) - 12, int(u_true) + 13)
        wts = np.clip(lum[row, cols], 0, None)
        assert wts.sum() > 0
        u_seen = (cols * wts).sum() / wts.sum()
        assert abs(u_seen - u_true) < 0.1, (row, u_seen, u_true)     # measured <= 0.02 px
        checked += 1
    assert checked >= 8


def _stripes(h, w, period=2):
    tex = np.zeros((h, w, 3), np.uint8)
    tex[:, (np.arange(w) % period) < period // 2] = 255
    return tex


@pytest.mark.parametrize("linear", [False, True])
def test_fine_stripes_far_away_average_to_their_mean(linear):
    """Mip-mapping: one-texel stripes seen at a grazing distance are many texels per pixel; the filtered
    render is their mean, a naive single-level bilinear sample of the same texture aliases."""
    h, w = 400, 2000
    ext = _patch(h, w, x_min=0.0, y_max=10.0)
    tex = _stripes(h, w)
    K = intrinsics(320, 240, fov_deg=50.0)
    R, t = look_at(np.array([-30.0, 0.0, 2.5]), np.array([50.0, 0.0, 0.0]))   # along the stripes' normal
    good = GroundTexture(tex, RES, ext, linear=linear)
    naive = GroundTexture(tex, RES, ext, linear=linear, max_aniso=1, lod_bias=-100.0)   # level 0 only
    rgb, cov = good.render(K, R, t, 320, 240)
    rgb_n, _ = naive.render(K, R, t, 320, 240)
    full = cov >= 1.0
    assert full.sum() > 2000
    mean = float(linear_to_srgb(0.5)) if linear else 0.5
    lum, lum_n = rgb[full].mean(axis=1), rgb_n[full].mean(axis=1)
    assert abs(lum.mean() - mean) < 0.02
    assert lum.std() < 0.02
    assert lum_n.std() > 0.15                          # the naive sample flickers between black and white
    assert lum_n.std() > 10 * lum.std()


def test_coverage_zero_above_the_horizon_one_on_the_field():
    h, w = 400, 800
    gt = GroundTexture(_const(h, w, (60, 120, 60)), RES, _patch(h, w, x_min=0.0, y_max=10.0))
    K = intrinsics(320, 240, fov_deg=60.0)
    R, t = look_at(np.array([-1.0, 0.0, 1.5]), np.array([10.0, 0.0, 1.0]))      # looks a little down
    rgb, cov = gt.render(K, R, t, 320, 240)
    # the horizon: image points of ground points far ahead along the view; above it, nothing
    far, _ = project(np.array([[1e6, 0.0, 0.0]]), K, R, t)
    v_hz = far[0, 1]
    assert 0 < v_hz < 239
    assert np.all(cov[: int(np.floor(v_hz - 1))] == 0)
    # a point on the field well inside the extent
    uv, _ = project(np.array([[5.0, 0.0, 0.0]]), K, R, t)
    u, v = np.round(uv[0]).astype(int)
    assert cov[v - 2:v + 3, u - 2:u + 3].min() == 1.0
    assert np.all((cov >= 0) & (cov <= 1))


def test_coverage_zero_for_ground_behind_the_camera():
    """A camera looking up sees no ground, though the plane's homography maps its pixels into the extent
    (the intersection is behind it)."""
    h, w = 400, 400
    ext = _patch(h, w, x_min=-10.0, y_max=10.0)
    gt = GroundTexture(_const(h, w, (60, 120, 60)), RES, ext)
    K = intrinsics(160, 120, fov_deg=40.0)
    R, t = look_at(np.array([0.0, 0.0, 2.0]), np.array([10.0, 0.0, 6.0]))       # 22 degrees up
    rgb, cov = gt.render(K, R, t, 160, 120)
    assert cov.max() == 0.0
    assert rgb.max() == 0.0
    M = gt.image_to_texel(K, R, t)
    p = M @ np.array([80.0, 60.0, 1.0])
    s, tt = p[:2] / p[2]
    assert p[2] < 0 and 0 <= s < w and 0 <= tt < h      # the naive projective map says "inside"


def test_coverage_is_the_pixel_area_at_the_extent_edge():
    h, w = 200, 200
    ext = _patch(h, w, x_min=0.0, y_max=5.0)
    gt = GroundTexture(_const(h, w, (60, 120, 60)), RES, ext)
    K = np.array([[400.0, 0.0, 159.5], [0.0, 400.0, 119.5], [0.0, 0.0, 1.0]])
    # straight down over the left edge x = 0 (image x is world +x when looking down with +y up the image)
    R = np.diag([1.0, -1.0, -1.0])
    eye = np.array([0.13, 0.0, 10.0])                   # the edge 0.13 m left of centre: 5.2 px
    t = -R @ eye
    _rgb, cov = gt.render(K, R, t, 320, 240)
    (u_edge, _), = project(np.array([[0.0, 0.0, 0.0]]), K, R, t)[0]
    cols = np.arange(320)
    want = np.clip(cols - u_edge + 0.5, 0, 1)           # area right of the edge in each pixel box
    assert np.allclose(cov[120], want, atol=1e-4)
    assert 0 < cov[120, int(np.floor(u_edge + 0.5))] < 1


def test_cache_returns_the_same_result_for_the_same_pose():
    h, w = 100, 100
    gt = GroundTexture(_const(h, w, (60, 120, 60)), RES, _patch(h, w))
    K, R, t = _top_down((-2.5, 2.5), 6.0, 64, 48)
    a = gt.render(K, R, t, 64, 48)
    b = gt.render(K.copy(), R.copy(), np.asarray(t).copy(), 64, 48)
    assert a is b
    assert not a[0].flags.writeable and not a[1].flags.writeable
    K2, R2, t2 = _top_down((-2.4, 2.5), 6.0, 64, 48)
    c = gt.render(K2, R2, t2, 64, 48)
    assert c is not a
    assert gt.render(K, R, t, 64, 48) is a


def test_over_composites_by_coverage():
    h, w = 100, 100
    gt = GroundTexture(_const(h, w, (0, 0, 255)), RES, _patch(h, w), linear=False)
    K = intrinsics(64, 48, fov_deg=60.0)
    R, t = look_at(np.array([-2.5, -6.0, 1.0]), np.array([-2.5, 2.5, 0.0]))
    rgb, cov = gt.render(K, R, t, 64, 48)
    assert 0 < cov.mean() < 1
    out = gt.over((0.0, 0.0, 1.0), K, R, t, 64, 48)
    assert np.allclose(out[..., 0], cov, atol=1e-6)                 # red ground over a blue backdrop
    assert np.allclose(out[..., 2], 1.0 - cov, atol=1e-6)


def test_texture_shape_must_match_res_and_extent():
    with pytest.raises(SetupError, match="res_m"):
        GroundTexture(_const(100, 100, (0, 0, 0)), RES, _patch(100, 120))
    with pytest.raises(SetupError, match="uint8"):
        GroundTexture(np.zeros((100, 100, 3), np.float32), RES, _patch(100, 100))


def test_procedural_field_at_its_own_resolution():
    """The 05k path: procedural_field's texture over its default extent."""
    from nfl_gsplat.field.procedural_field import render_field_texture

    gt = GroundTexture(render_field_texture(res_m=0.25), 0.25)
    K = intrinsics(192, 108, fov_deg=55.0)
    R, t = look_at(np.array([2.0, -34.0, 14.0]), np.array([0.0, 0.0, 1.0]))
    rgb, cov = gt.render(K, R, t, 192, 108)
    assert cov[-1].min() == 1.0 and cov[0].max() == 0.0           # field below, beyond it above
    assert rgb[cov == 1].max() > 0.8                                # the white lines are drawn


def test_bodies_composite_over_the_texture_background():
    """05k's texture mode: the field is st.render's background, the one invisible stand-in Gaussian draws
    nothing, and a body (z > 0) covers the ground."""
    import torch

    from nfl_gsplat.compositing import splat_torch as st
    from nfl_gsplat.compositing.merge_ply import batch_from_arrays
    from nfl_gsplat.compositing.mesh_to_gaussians import merge

    h, w = 100, 100
    gt = GroundTexture(_const(h, w, (0, 200, 0)), RES, _patch(h, w), linear=False)
    K, R, t = _top_down((-2.5, 2.5), 6.0, 80, 60)
    standin = batch_from_arrays(np.zeros((1, 3), np.float32), np.array([[1, 0, 0, 0]], np.float32),
                                np.full((1, 3), -9.0, np.float32), np.array([-30.0], np.float32),
                                np.zeros((1, 3, 1), np.float32))
    bg = torch.from_numpy(gt.over((0.06, 0.06, 0.08), K, R, t, 80, 60))
    alone = st.render(st.SceneParams.from_batch(standin), K, R, t, crop=(0, 0, 80, 60), background=bg)
    assert torch.equal(alone, bg)
    body = batch_from_arrays(np.array([[-2.5, 2.5, 1.0]], np.float32), np.array([[1, 0, 0, 0]], np.float32),
                             np.log(np.full((1, 3), 0.15, np.float32)), np.array([6.0], np.float32),
                             ((np.array([[[1.0], [0.0], [0.0]]], np.float32) - 0.5) / st.SH_C0))
    img = st.render(st.SceneParams.from_batch(merge([standin, body])), K, R, t, crop=(0, 0, 80, 60),
                    background=bg).numpy()
    (u, v), = project(np.array([[-2.5, 2.5, 1.0]]), K, R, t)[0]
    assert img[int(round(v)), int(round(u)), 0] > 0.95          # the red body over the green field
    (u, v), = project(np.array([[-1.0, 2.5, 0.0]]), K, R, t)[0]     # the turf beside him
    assert np.allclose(img[int(round(v)), int(round(u))], [0.0, 200 / 255.0, 0.0], atol=1e-6)


def _parse_05k(argv, monkeypatch):
    """05k's parsed arguments for ``argv`` without running it (the heavy imports follow the parse)."""
    import runpy
    import sys
    from pathlib import Path

    class _Parsed(Exception):
        pass

    def grab(self, args=None, namespace=None):
        raise _Parsed(_REAL_PARSE(self, args, namespace))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", grab)
    monkeypatch.setattr(sys, "argv", ["05k_render_hifi.py", *argv])
    script = Path(__file__).resolve().parents[1] / "scripts" / "05k_render_hifi.py"
    mod = runpy.run_path(str(script), run_name="not_main")
    with pytest.raises(_Parsed) as caught:
        mod["main"]()
    return caught.value.args[0]


def test_05k_field_mode_flags(monkeypatch):
    base = ["--play-dir", "p", "--out-dir", "o"]
    args = _parse_05k(base, monkeypatch)
    assert args.field_mode == "splat"                     # the default output is unchanged
    assert args.field_tex_res_m == pytest.approx(0.03)
    args = _parse_05k(base + ["--field-mode", "texture", "--field-tex-res-m", "0.05"], monkeypatch)
    assert args.field_mode == "texture" and args.field_tex_res_m == pytest.approx(0.05)
    with pytest.raises(SystemExit):
        _parse_05k(base + ["--field-mode", "warp"], monkeypatch)


@pytest.mark.parametrize("max_aniso", [64, 200])
def test_many_taps_neither_wrap_nor_collide(max_aniso):
    """n_taps was an int8 and the pixel sort key was ``two * 64 + n_taps``: at 64+ taps the blocks mixed and at
    128+ the count wrapped negative. A grazing view needs hundreds of taps; a constant texture must stay constant."""
    h, w = 400, 400
    bgr = (62, 122, 58)
    gt = GroundTexture(_const(h, w, bgr), RES, _patch(h, w, x_min=-10.0, y_max=10.0), max_aniso=max_aniso)
    K = intrinsics(320, 240, fov_deg=60.0)
    R, t = look_at(np.array([0.0, -9.0, 0.05]), np.array([0.0, 0.0, 0.0]))
    rgb, cov = gt.render(K, R, t, 320, 240)
    on = cov >= 1.0
    assert on.sum() > 500
    assert np.abs(rgb[on] - np.array(bgr[::-1], np.float32) / 255.0).max() < 1.0 / 255.0


def test_output_linear_is_the_filtered_light_before_the_srgb_encode():
    h, w = 200, 200
    bgr = (62, 122, 58)
    K = intrinsics(320, 240, fov_deg=70.0)
    R, t = look_at(np.array([0.0, -4.0, 1.5]), np.array([0.0, 0.0, 0.0]))
    enc, cov = GroundTexture(_const(h, w, bgr), RES, _patch(h, w)).render(K, R, t, 320, 240)
    lin, _ = GroundTexture(_const(h, w, bgr), RES, _patch(h, w), output_linear=True).render(K, R, t, 320, 240)
    full = cov >= 1.0
    assert full.sum() > 1000
    assert np.abs(linear_to_srgb(lin[full]) - enc[full]).max() < 2.0 / 255.0
    assert np.all(lin[full] < enc[full] - 1e-3)             # green 122 is not 0 or 255: linear is darker

