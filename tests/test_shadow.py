"""Ground shadows and contact (render.shadow): built on the ground plane, warped into the camera."""
import numpy as np
import pytest

from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at
from nfl_gsplat.render import shadow as sh


def _box(cx=0.0, cy=0.0, half=0.3, z0=0.0, z1=1.8):
    """A closed box mesh (12 triangles) standing on the turf."""
    x0, x1, y0, y1 = cx - half, cx + half, cy - half, cy + half
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6], [0, 4, 5], [0, 5, 1],
                  [1, 5, 6], [1, 6, 2], [2, 6, 7], [2, 7, 3], [3, 7, 4], [3, 4, 0]])
    return v, f


def test_a_point_lands_under_itself_with_the_light_overhead_and_downwind_otherwise():
    assert np.allclose(sh.project_to_ground([[2.0, 3.0, 1.0]], light=(0, 0, 1)), [[2.0, 3.0]])
    g = sh.project_to_ground([[0.0, 0.0, 1.0]], light=(1.0, 0.0, 1.0))      # light at 45 deg toward +x
    assert np.allclose(g, [[-1.0, 0.0]])
    assert np.allclose(sh.project_to_ground([[5.0, 1.0, 0.0]]), [[5.0, 1.0]])


def test_a_light_near_the_horizon_is_refused():
    with pytest.raises(ValueError, match="too low"):
        sh.project_to_ground([[0, 0, 1.0]], light=(1.0, 0.0, 0.05))


def test_rasterize_is_a_union_not_even_odd():
    tri = np.array([[[0, 0], [10, 0], [0, 10]], [[2, 2], [12, 2], [2, 12]]], float)
    m = sh.rasterize_triangles(tri, (14, 14))
    assert m[3, 3]                       # inside both: cv2.fillPoly leaves this empty
    assert m[1, 1] and m[10, 3]
    assert not m[13, 13]
    # the area of one right triangle of legs 10 is about 50 cells
    one = sh.rasterize_triangles(tri[:1], (14, 14))
    assert 40 <= one.sum() <= 60


def test_rasterize_handles_slivers_and_clips_to_the_grid():
    tri = np.array([[[-5, -5], [300, 4], [-5, 6]]], float)                 # long, partly off-grid
    m = sh.rasterize_triangles(tri, (20, 20))
    assert m.any() and m.shape == (20, 20)
    assert not sh.rasterize_triangles(np.zeros((0, 3, 2)), (4, 4)).any()


def test_shadow_falls_away_from_the_light_with_its_opacity():
    v, f = _box()
    gs = sh.shadow_map([(v, f)], light=(0.0, -1.0, 1.0), softness_m=0.0, contact=0.0, res_m=0.05)
    M = gs.cell_to_ground()

    def at(x, y):
        c, r, _ = np.linalg.solve(M, [x, y, 1.0])
        return gs.factor[int(r), int(c)]

    assert at(0.0, 1.0) == pytest.approx(1 - sh.OPACITY, abs=1e-6)    # downwind of a 1.8 m box: shadow to y = 2.1
    assert at(0.0, -0.9) == pytest.approx(1.0)                          # upwind: lit
    assert at(0.8, 1.0) == pytest.approx(1.0)                           # beside it


def test_shadow_is_even_where_the_body_overlaps_itself():
    """Two stacked boxes project onto the same cells; the shadow there is no darker than elsewhere."""
    a, fa = _box()
    b, fb = _box(z0=0.2, z1=1.0)
    gs = sh.shadow_map([(a, fa), (b, fb)], light=(0, 0, 1), softness_m=0.0, contact=0.0, res_m=0.05)
    dark = gs.factor[gs.factor < 1]
    assert np.allclose(dark, 1 - sh.OPACITY)


def test_contact_blob_fades_as_the_foot_rises():
    planted = sh.shadow_map([], ankles=[[0, 0, sh.ANKLE_REST_Z_M]], res_m=0.02)
    raised = sh.shadow_map([], ankles=[[0, 0, sh.ANKLE_REST_Z_M + 0.2]], res_m=0.02)
    assert planted.factor.min() == pytest.approx(1 - sh.CONTACT, abs=0.03)
    assert raised.factor.min() == pytest.approx(1.0)
    assert sh.shadow_map([]) is None


def test_the_factor_lands_where_the_camera_sees_the_ground_and_not_in_the_sky():
    W, H = 320, 180
    K = intrinsics(W, H, fov_deg=60.0)
    R, t = look_at(np.array([0.0, -20.0, 6.0]), np.array([0.0, 0.0, 0.0]))
    v, f = _box()
    gs = sh.shadow_map([(v, f)], light=(0.0, 0.0, 1.0), softness_m=0.0, contact=0.0, res_m=0.02)
    img = sh.factor_image(gs, K, R, t, W, H)
    q = K @ (np.asarray(R) @ np.array([0.0, 0.0, 0.0]) + np.asarray(t).reshape(3))
    u, w = int(round(q[0] / q[2])), int(round(q[1] / q[2]))
    assert img[w, u] == pytest.approx(1 - sh.OPACITY, abs=0.02)        # the box's footprint
    assert img[0].min() == pytest.approx(1.0)                         # the top row looks above the horizon
    vis = sh.ground_visible(K, R, W, H)
    assert vis[-1].all() and not vis[0].any()


def test_shade_image_multiplies_numpy_and_torch_alike():
    W, H = 64, 48
    K = intrinsics(W, H, fov_deg=60.0)
    R, t = look_at(np.array([0.0, -6.0, 4.0]), np.array([0.0, 0.0, 0.0]))
    v, f = _box(half=0.5)
    gs = sh.shadow_map([(v, f)], light=(0.0, 0.0, 1.0), contact=0.0)
    img = np.full((H, W, 3), 0.5, np.float32)
    out = sh.shade_image(img, gs, K, R, t)
    assert out.min() < 0.5 and out.max() == pytest.approx(0.5)
    assert sh.shade_image(img, None, K, R, t) is img
    torch = pytest.importorskip("torch")
    out_t = sh.shade_image(torch.from_numpy(img), gs, K, R, t)
    assert np.allclose(out_t.numpy(), out, atol=1e-6)
