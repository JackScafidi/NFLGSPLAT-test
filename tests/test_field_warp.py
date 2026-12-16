"""render.field_warp: the field as a texture through the ground homography (05k --field-mode warp)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from nfl_gsplat.compositing import splat_torch as st
from nfl_gsplat.compositing.merge_ply import batch_from_arrays
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
from nfl_gsplat.field.procedural_field import render_field_texture, texture_extent, texture_to_gaussians
from nfl_gsplat.render import field_warp as fw

EXT = texture_extent()


def _shape(res):
    x_min, x_max, y_min, y_max = EXT
    return int(round((y_max - y_min) / res)), int(round((x_max - x_min) / res))


def _down_camera(x, y, height, f, W, H):
    """A camera ``height`` m over ``(x, y)`` looking straight down, image right = +x."""
    R = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, -1.0]])
    C = np.array([x, y, height])
    K = np.array([[f, 0.0, W / 2], [0.0, f, H / 2], [0.0, 0.0, 1.0]])
    return K, R, -R @ C


@pytest.fixture
def one_thread():
    n = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(n)


def test_the_homography_projects_ground_points_like_the_pinhole():
    R, t = look_at(np.array([5.0, -40.0, 15.0]), np.array([0.0, 2.0, 0.0]))
    K = intrinsics(640, 360, fov_deg=50)
    H = fw.ground_homography(K, R, t)
    rng = np.random.default_rng(0)
    pts = np.column_stack([rng.uniform(-50, 50, 20), rng.uniform(-25, 25, 20), np.zeros(20)])
    cam = pts @ R.T + t
    uv = cam @ K.T
    uv = uv[:, :2] / uv[:, 2:]
    h = np.column_stack([pts[:, :2], np.ones(20)]) @ H.T
    assert np.allclose(h[:, 2], cam[:, 2])                      # w is the camera depth
    assert np.allclose(h[:, :2] / h[:, 2:], uv, atol=1e-9)


def test_pixel_ground_inverts_the_homography_and_rejects_the_sky():
    W, H = 160, 90
    R, t = look_at(np.array([0.0, -30.0, 6.0]), np.array([0.0, 30.0, 4.0]))     # looking slightly up
    K = intrinsics(W, H, fov_deg=60)
    xy, jac, ground = fw.pixel_ground(K, R, t, W, H)
    # the world ray of each pixel: down means ground, up means sky
    v, u = np.mgrid[0:H, 0:W].astype(float)
    d = np.stack([u, v, np.ones_like(u)], -1) @ (R.T @ np.linalg.inv(K)).T
    assert ground.any() and (~ground).any()
    assert np.array_equal(ground.numpy(), d[..., 2] < 0)
    assert not ground[0].any() and ground[-1].all()             # sky at the top, turf at the bottom
    # every ground hit projects back onto its own pixel
    g = ground.numpy()
    P = np.column_stack([xy.numpy()[g], np.zeros(g.sum())]) @ R.T + t
    assert (P[:, 2] > 0).all()
    back = P @ K.T
    assert np.allclose(back[:, :2] / back[:, 2:], np.column_stack([u[g], v[g]]), atol=1e-6)
    # the analytic Jacobian matches a finite difference
    i, j = H - 5, W // 3
    Hi = np.linalg.inv(fw.ground_homography(K, R, t))

    def hit(uu, vv):
        p = Hi @ [uu, vv, 1.0]
        return p[:2] / p[2]

    fd = np.column_stack([(hit(j + 1e-3, i) - hit(j - 1e-3, i)) / 2e-3,
                          (hit(j, i + 1e-3) - hit(j, i - 1e-3)) / 2e-3])
    assert np.allclose(jac[i, j].numpy(), fd, rtol=1e-5)


def test_a_head_on_camera_over_a_texel_shows_its_colour():
    res = 0.5
    rng = np.random.default_rng(1)
    tex = rng.integers(0, 256, (*_shape(res), 3), dtype=np.uint8)
    pyr = fw.build_pyramid(tex, res, EXT)
    col, row = 100, 40
    x = EXT[0] + (col + 0.5) * res
    y = EXT[3] - (row + 0.5) * res
    W, H = 64, 48
    K, R, t = _down_camera(x, y, 10.0, f=80.0, W=W, H=H)       # a texel spans 4 px: magnified, level 0
    img, mask = fw.draw_field(pyr, res, EXT, K, R, t, W, H, (0.0, 0.0, 0.0))
    assert mask.all()
    got = img[H // 2, W // 2].numpy()
    want = tex[row, col, ::-1].astype(np.float32) / 255.0       # BGR texture, RGB render
    assert np.allclose(got, want, atol=1e-5)
    # one texel to the right (+x) is the next column; one down the image (-y) the next row
    assert np.allclose(img[H // 2, W // 2 + 4].numpy(), tex[row, col + 1, ::-1] / 255.0, atol=1e-5)
    assert np.allclose(img[H // 2 + 4, W // 2].numpy(), tex[row + 1, col, ::-1] / 255.0, atol=1e-5)


def test_outside_the_texture_and_above_the_horizon_is_the_background():
    res = 1.0
    tex = np.full((*_shape(res), 3), 200, np.uint8)
    pyr = fw.build_pyramid(tex, res, EXT)
    W, H = 80, 60
    bg = torch.rand(H, W, 3)
    K, R, t = _down_camera(EXT[1], 0.0, 20.0, f=40.0, W=W, H=H)   # straddles the end of the texture
    img, mask = fw.draw_field(pyr, res, EXT, K, R, t, W, H, bg)
    assert mask[:, : W // 2 - 1].all() and not mask[:, W // 2 + 1:].any()
    assert torch.equal(img[~mask], bg[~mask])
    assert torch.allclose(img[mask], torch.tensor(200 / 255.0))
    with pytest.raises(ValueError, match="background image"):
        fw.draw_field(pyr, res, EXT, K, R, t, W, H, torch.zeros(H, W + 1, 3))
    with pytest.raises(ValueError, match="differ from the pyramid"):
        fw.draw_field(pyr, 0.5, EXT, K, R, t, W, H, (0, 0, 0))


def test_the_pyramid_levels_are_aligned_box_averages():
    res = 0.5
    tex = np.random.default_rng(2).integers(0, 256, (*_shape(res), 3), dtype=np.uint8)
    pyr = fw.build_pyramid(tex, res, EXT)
    assert min(pyr.levels[-1].shape[2:]) == 1 and len(pyr.levels) > 5
    rgb = tex[:, :, ::-1].astype(np.float64) / 255.0
    assert np.allclose(pyr.levels[1][0, :, 3, 5].numpy(), rgb[6:8, 10:12].mean((0, 1)), atol=1e-6)
    with pytest.raises(ValueError, match="uint8"):
        fw.build_pyramid(tex.astype(np.float32), res, EXT)


def test_a_checkerboard_at_a_grazing_angle_does_not_alias():
    res = 0.12
    rows, cols = _shape(res)
    rr, cc = np.mgrid[0:rows, 0:cols]
    tex = np.repeat((((rr + cc) % 2) * 255).astype(np.uint8)[..., None], 3, axis=2)
    pyr = fw.build_pyramid(tex, res, EXT)
    W, H = 320, 180
    R, t = look_at(np.array([0.0, -40.0, 3.0]), np.array([0.0, 0.0, 0.0]))     # 4 degrees: grazing
    K = intrinsics(W, H, fov_deg=55)
    img, mask = fw.draw_field(pyr, res, EXT, K, R, t, W, H, (0.0, 0.0, 0.0))
    g = img[..., 0].numpy()
    m = mask.numpy()
    # far rows: every texel smaller than a pixel. A point sample there is the moire of a
    # 1-texel checker (values anywhere in [0, 1]); the filtered field is flat grey.
    xy, jac, _ground = fw.pixel_ground(K, R, t, W, H)
    texels_per_px = np.abs(np.linalg.det(jac.numpy())) / res ** 2
    far = m & (texels_per_px > 4.0)
    assert far.sum() > 500
    assert abs(g[far].mean() - 0.5) < 0.02
    assert np.abs(g[far] - 0.5).max() < 0.1
    # the same pixels point-sampled do alias, so the bound above is not vacuous
    col = np.floor((xy[..., 0].numpy() - EXT[0]) / res).astype(int)
    row = np.floor((EXT[3] - xy[..., 1].numpy()) / res).astype(int)
    point = tex[np.clip(row[far], 0, rows - 1), np.clip(col[far], 0, cols - 1), 0] / 255.0
    assert np.abs(point - 0.5).max() > 0.4


def test_warp_and_splat_fields_agree_on_the_ground(one_thread):
    res = 0.12
    W, H = 320, 180
    tex = render_field_texture(res)
    R, t = look_at(np.array([2.0, -34.0, 13.0]), np.array([0.0, 0.0, 1.0]))    # 05k's default eye offset
    K = intrinsics(W, H, fov_deg=55)
    bg = (0.06, 0.06, 0.08)
    xyz, rot, scale, opac, f_dc = texture_to_gaussians(tex, res)
    field = batch_from_arrays(xyz, rot, scale, opac, np.asarray(f_dc, np.float32)[:, :, None])
    with torch.no_grad():
        splat = st.render(st.SceneParams.from_batch(field), K, R, t, crop=(0, 0, W, H), background=bg)
    warp, mask = fw.draw_field(fw.build_pyramid(tex, res, EXT), res, EXT, K, R, t, W, H, bg)
    m = mask.numpy()
    assert m.mean() > 0.5
    # inset from the field's outer edge, where the splats' soft rim and the warp's hard one differ
    inner = m & np.roll(m, 3, 0) & np.roll(m, -3, 0) & np.roll(m, 3, 1) & np.roll(m, -3, 1)
    diff = splat.numpy()[inner].mean(0) - warp.numpy()[inner].mean(0)
    # the splats run ~0.015 darker: the background shows through between their centres
    assert np.abs(diff).max() < 0.03, diff


def _load_05k():
    spec = importlib.util.spec_from_file_location(
        "render_hifi_05k", Path(__file__).resolve().parents[1] / "scripts" / "05k_render_hifi.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_hifi_05k"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_05k_draws_the_field_as_splats_unless_asked():
    ap = _load_05k().build_parser()
    base = ["--play-dir", "p", "--out-dir", "o"]
    assert ap.parse_args(base).field_mode == "splat"
    assert ap.parse_args(base + ["--field-mode", "warp"]).field_mode == "warp"
    with pytest.raises(SystemExit):
        ap.parse_args(base + ["--field-mode", "mesh"])
