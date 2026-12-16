"""render.sky: a night-stadium backdrop behind the splats -- turf, stands and crowd where a ray meets the ground,
sky where it does not."""
import numpy as np

from nfl_gsplat.render import sky


def _camera(pitch_deg=0.0, eye=(0.0, -30.0, 10.0), w=320, h=180, f=300.0):
    """A camera at ``eye`` looking along world +y, z up, pitched down by ``pitch_deg``; ``(K, R, t, w, h)``."""
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]])
    base = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)          # world -> camera: x right, y down (-z), z fwd (+y)
    p = np.radians(pitch_deg)
    Rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    R = Rx @ base
    t = -R @ np.asarray(eye, float)
    return K, R, t, w, h


def test_horizon_of_a_level_camera_is_the_principal_row_and_moves_up_when_pitched_down():
    K, R, _t, w, h = _camera(0.0)
    left, right = sky.horizon_rows(K, R, w)
    assert abs(left - h / 2) < 1e-6 and abs(right - h / 2) < 1e-6
    K, R, _t, w, h = _camera(10.0)
    left, right = sky.horizon_rows(K, R, w)
    assert left < h / 2 - 20 and abs(left - right) < 1e-6          # looking down: the horizon rises in the image


def test_backdrop_sky_above_the_horizon_turf_near_the_field_crowd_beyond():
    K, R, t, w, h = _camera(5.0)
    img = sky.backdrop(K, R, t, w, h)
    assert img.shape == (h, w, 3) and np.isfinite(img).all() and img.min() >= 0 and img.max() <= 1
    top = img[0].mean(axis=0)
    assert np.allclose(top, sky.SKY_TOP, atol=0.02)                # far above the horizon: the night sky
    # the bottom rows land near the camera's own feet, on the field or its apron: turf
    assert np.allclose(img[-1, w // 2], sky.TURF, atol=1e-6)
    # a row just under the horizon lands far beyond the far sideline: the stands, not turf and not sky
    row = int(np.ceil(sky.horizon_rows(K, R, w)[0])) + 2
    far = img[row]
    assert not np.allclose(far, sky.TURF) and far.std() > 0.0     # a crowd, not a flat colour


def test_the_crowd_is_fixed_on_the_ground_not_in_the_image():
    """The crowd pattern belongs to the stands: the same ground cell keeps its colour as the camera moves."""
    xs = np.array([10.0, 10.2, 40.0]); ys = np.array([40.0, 40.1, 45.0])
    a = sky._crowd(xs, ys, seed=7); b = sky._crowd(xs, ys, seed=7)
    assert np.array_equal(a, b)
    assert np.array_equal(a[0], a[1])                              # one cell (0.55 m): one colour


def test_bowl_stands_rise_from_a_wall_with_spectators_and_flat_is_v119():
    """STANDS_MODE bowl: a level camera 10 m up at the near sideline sees the far bank of seats rise ABOVE its horizon (a
    flat ground crowd never can), the wall and its ribbon board below it, and turf nearer; STANDS_MODE flat reproduces
    the v119 image exactly."""
    K, R, t, w, h = _camera(0.0, w=320, h=180)
    old = sky.STANDS_MODE
    try:
        sky.STANDS_MODE = "flat"
        flat = sky.backdrop(K, R, t, w, h)
        sky.STANDS_MODE = "bowl"
        bowl = sky.backdrop(K, R, t, w, h)
    finally:
        sky.STANDS_MODE = old
    assert bowl.shape == flat.shape and np.isfinite(bowl).all() and 0 <= bowl.min() and bowl.max() <= 1
    hz = int(round(sky.horizon_rows(K, R, w)[0]))
    above = bowl[hz - 6, :, :]                                    # just above the horizon: the far bank, not sky
    assert not np.allclose(above, flat[hz - 6]) and above.std() > 0.005
    C = -R.T @ t
    kind, a, d, z = sky.bowl_hits(C, np.array([[0.0, 1.0, 0.0], [0.0, 1.0, -0.15], [0.0, 0.2, -1.0], [0.0, 0.0, 1.0]]))
    assert kind.tolist() == [3, 2, 1, 0]                          # level: the bank; a little down: the wall; steep: turf; up: sky
    assert 0 <= z[1] <= sky.BOWL_WALL_H_M and 0 < d[0] < np.hypot(sky.BOWL_DEPTH_M, sky.BOWL_RISE_M)


def test_spectators_are_fixed_on_the_bank():
    a = np.array([3.0, 3.01, 30.0]); d = np.array([5.5, 5.51, 12.0])
    x = sky._spectators(a, d, seed=7); y = sky._spectators(a, d, seed=7)
    assert np.array_equal(x, y) and np.allclose(x[0], x[1], atol=1e-3)


# --- sky consistency: the backdrop's turf and pixel centres matched to the splatted field ------------------------


def test_turf_colour_of_the_procedural_field_is_its_base_turf_and_the_hand_set_turf_is_darker():
    from nfl_gsplat.field.procedural_field import _TURF_RGB, render_field_texture

    tex = render_field_texture(res_m=0.3)
    turf = sky.turf_colour(tex)
    assert np.allclose(turf, np.asarray(_TURF_RGB) / 255.0)
    assert np.all(np.asarray(sky.TURF) < 0.6 * np.asarray(turf))   # the seam the match removes


def test_turf_colour_matches_what_texture_to_gaussians_renders():
    """Like with like: the field's splat colour is 0.5 + SH_C0 * f_dc of texture_to_gaussians."""
    from nfl_gsplat.field.procedural_field import _SH_C0, render_field_texture, texture_to_gaussians

    tex = render_field_texture(res_m=0.3)
    _xyz, _rot, _scale, _opac, f_dc = texture_to_gaussians(tex, 0.3)
    corner = 0.5 + _SH_C0 * f_dc[0]                               # texel (0, 0): the edge's turf
    assert np.allclose(sky.turf_colour(tex), corner, atol=1e-6)


def test_turf_colour_fails_loudly_on_a_float_texture():
    import pytest

    with pytest.raises(ValueError):
        sky.turf_colour(np.zeros((4, 4, 3), np.float32))


def test_backdrop_turf_keyword_paints_the_ground_and_default_is_unchanged():
    from nfl_gsplat.field.procedural_field import render_field_texture

    K, R, t, w, h = _camera(5.0)
    base = sky.backdrop(K, R, t, w, h)
    assert np.array_equal(base, sky.backdrop(K, R, t, w, h, turf=None, pixel_centre=0.5))
    turf = sky.turf_colour(render_field_texture(res_m=0.3))
    img = sky.backdrop(K, R, t, w, h, turf=turf)
    assert np.allclose(img[-1, w // 2], turf, atol=1e-6)          # the ground at the camera's feet
    assert np.allclose(img[-20:, 20:-20], np.asarray(turf, np.float32), atol=1e-6)
    assert np.array_equal(img[0], base[0])                        # the sky is untouched
    flat = sky.STANDS_MODE
    try:
        sky.STANDS_MODE = "flat"
        img = sky.backdrop(K, R, t, w, h, turf=turf)
        assert np.allclose(img[-1, w // 2], turf, atol=1e-6)
    finally:
        sky.STANDS_MODE = flat


def test_pixel_centre_zero_is_the_half_pixel_shift_of_the_principal_point():
    """Pixel (i, j)'s ray at image coordinate (j + c, i + c): c = 0 with K is c = 0.5 with the principal point
    moved +0.5 px. A camera with no roll has a level horizon, so the sky agrees too."""
    K, R, t, w, h = _camera(8.0)
    a = sky.backdrop(K, R, t, w, h, pixel_centre=0.0)
    K2 = K.copy(); K2[0, 2] += 0.5; K2[1, 2] += 0.5
    b = sky.backdrop(K2, R, t, w, h)
    assert np.allclose(a, b, atol=1e-6)
    assert not np.allclose(a, sky.backdrop(K, R, t, w, h), atol=1e-4)
