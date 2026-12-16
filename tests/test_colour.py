"""render.colour: sRGB <-> linear light, and what 05k --linear changes about lighting and compositing."""
import numpy as np
import pytest
import torch

from nfl_gsplat.compositing import splat_torch as st
from nfl_gsplat.compositing.merge_ply import batch_from_arrays
from nfl_gsplat.render import colour as col
from nfl_gsplat.render import shade

KC_RED = (0.89, 0.09, 0.22)          # 05k TEAM_RGB["KC"], an sRGB value picked off the film
TURF = (58 / 255, 122 / 255, 62 / 255)


def _luminance(lin):
    """Rec.709 relative luminance of LINEAR rgb."""
    return np.asarray(lin, float) @ np.array([0.2126, 0.7152, 0.0722])


def test_every_8_bit_value_survives_the_round_trip():
    v = np.arange(256) / 255.0
    assert np.array_equal(col.to_uint8(col.linear_to_srgb(col.srgb_to_linear(v))), np.arange(256))
    t = torch.arange(256, dtype=torch.float32) / 255.0
    assert np.array_equal(col.to_uint8(col.linear_to_srgb(col.srgb_to_linear(t))), np.arange(256))


def test_known_values_of_the_standard_curve():
    # IEC 61966-2-1: mid-grey 0.5 encoded is 21.4% of the light; 18% grey encodes to 0.461
    assert col.srgb_to_linear(np.array(0.5)) == pytest.approx(0.214041, abs=1e-6)
    assert col.linear_to_srgb(np.array(0.18)) == pytest.approx(0.461356, abs=1e-6)
    assert col.srgb_to_linear(np.array(0.04045)) == pytest.approx(0.04045 / 12.92, abs=1e-9)
    assert float(col.srgb_to_linear(np.array(0.0))) == 0.0 and float(col.srgb_to_linear(np.array(1.0))) == 1.0


def test_curve_is_continuous_and_increasing_through_the_knee():
    x = np.linspace(0, 1, 100001)
    y = col.srgb_to_linear(x)
    assert np.all(np.diff(y) > 0)
    assert np.max(np.abs(np.diff(y))) < 1e-4                      # no jump at 0.04045
    z = col.linear_to_srgb(np.linspace(0, 1, 100001))
    assert np.all(np.diff(z) >= 0) and np.max(np.abs(np.diff(z))) < 2e-3   # steep but continuous near 0


def test_numpy_and_torch_agree_and_out_of_range_clamps():
    x = np.array([-0.2, 0.0, 0.01, 0.3, 0.9, 1.0, 1.7])
    a = col.srgb_to_linear(x)
    b = col.srgb_to_linear(torch.tensor(x, dtype=torch.float64)).numpy()
    assert np.allclose(a, b, atol=1e-12) and a[0] == 0.0 and a[-1] == 1.0
    assert np.allclose(col.linear_to_srgb(x), col.linear_to_srgb(torch.tensor(x, dtype=torch.float64)).numpy())


def test_encode_has_finite_gradients_down_to_black():
    t = torch.tensor([0.0, 1e-6, 0.002, 0.5, 1.0], requires_grad=True)
    col.linear_to_srgb(t).sum().backward()
    assert torch.isfinite(t.grad).all()


def test_to_uint8_rounds_where_the_default_path_truncates():
    x = np.array([0.0, 0.5 / 255, 0.999 / 255, 254.6 / 255, 1.0])
    assert col.to_uint8(x).tolist() == [0, 0, 1, 255, 255]
    assert (255 * x).astype(np.uint8).tolist() == [0, 0, 0, 254, 255]


def _batch(rgb, sh_k=1):
    n = len(rgb)
    sh = np.zeros((n, 3, sh_k), np.float32)
    sh[:, :, 0] = (np.asarray(rgb, np.float32) - 0.5) / col.SH_C0
    return batch_from_arrays(np.zeros((n, 3), np.float32), np.tile([1, 0, 0, 0], (n, 1)).astype(np.float32),
                             np.zeros((n, 3), np.float32), np.zeros(n, np.float32), sh)


def test_batch_to_linear_decodes_the_dc_colour_and_nothing_else():
    b = _batch([KC_RED, (1.0, 1.0, 1.0), (0.0, 0.0, 0.0)])
    lin = col.batch_to_linear(b)
    got = lin.sh[:, :, 0] * col.SH_C0 + 0.5
    assert np.allclose(got, col.srgb_to_linear(np.array([KC_RED, (1, 1, 1), (0, 0, 0)])), atol=1e-6)
    for name in ("xyz", "rot", "scale", "opacity"):
        assert np.array_equal(getattr(lin, name), getattr(b, name))
    assert col.batch_to_linear(None) is None


def test_batch_to_linear_refuses_view_dependent_colour():
    with pytest.raises(ValueError, match="degree-0"):
        col.batch_to_linear(_batch([KC_RED], sh_k=4))


def test_an_unlit_patch_renders_its_kit_colour_exactly_in_linear():
    """ambient 1, no diffuse: decode, multiply by 1, encode -- the kit's own 8-bit colour, every channel."""
    n = np.array([[0.0, 0.0, 1.0]])
    kit = np.array([KC_RED, TURF, (0.95, 0.95, 0.95), (0.11, 0.22, 0.34)])
    f = shade.lighting(np.repeat(n, len(kit), 0), ambient=1.0, diffuse=0.0, bounce=0.0)
    assert np.array_equal(col.to_uint8(col.linear_to_srgb(col.srgb_to_linear(kit) * f[:, None])), col.to_uint8(kit))


@pytest.mark.parametrize("normal, light", [
    ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),          # edge-on to the light: ambient only
    ((0.0, 0.0, 1.0), (0.0, 0.0, 1.0)),          # facing it: ambient + diffuse
    ((1.0, 0.0, -1.0), (0.0, 0.0, 1.0)),         # facing down, away from it: ambient + the turf's bounce
])
def test_the_linear_light_set_reads_as_the_gamma_set_on_a_grey(normal, light):
    """The known lit patch: a 0.5 grey lit by each set. The linear set was carried over from the gamma one, so the
    encoded result matches at the far side, full light and the underside (to 0.02); only the blending changes."""
    n = np.asarray([normal], float)
    n = n / np.linalg.norm(n, axis=1, keepdims=True)
    gamma = min(1.0, 0.5 * shade.lighting(n, light=light)[0])
    lin = col.linear_to_srgb(col.srgb_to_linear(np.array(0.5)) * shade.lighting(n, light=light, **shade.LINEAR_LIGHT)[0])
    assert float(lin) == pytest.approx(gamma, abs=0.02)


def test_both_light_sets_clip_a_white_kit_facing_the_light():
    """Neither set keeps ambient + diffuse <= 1: a white kit turned to the key light saturates in both (a tuning
    question for the stills, recorded here so a change to it is deliberate)."""
    n = np.array([[0.0, 0.0, 1.0]])
    assert shade.lighting(n, light=(0, 0, 1))[0] > 1.0
    assert shade.lighting(n, light=(0, 0, 1), **shade.LINEAR_LIGHT)[0] > 1.0


def _edge_render(fg_rgb, bg_rgb, linear: bool):
    """One large opaque-ish splat of ``fg`` over a flat ``bg``, through splat_torch, returned as encoded floats and
    the splat's alpha per pixel; ``linear`` runs the 05k --linear path (decode in, composite, encode out)."""
    sh = np.zeros((1, 3, 1), np.float32)
    c = col.srgb_to_linear(np.array(fg_rgb)) if linear else np.array(fg_rgb)
    sh[0, :, 0] = (c - 0.5) / col.SH_C0
    sigma = 0.25                                                # metres, 10 m away, f=500 -> 12.5 px
    b = batch_from_arrays(np.array([[0, 0, 10.0]], np.float32), np.array([[1, 0, 0, 0]], np.float32),
                          np.log(np.array([[sigma, sigma, 1e-3]], np.float32)), np.array([3.0], np.float32), sh)
    sp = st.SceneParams.from_batch(b)
    K = np.array([[500.0, 0, 32], [0, 500.0, 32], [0, 0, 1]])
    bg = tuple(col.srgb_to_linear(np.array(bg_rgb)).tolist()) if linear else tuple(bg_rgb)
    with torch.no_grad():
        img, T = st.render(sp, K, np.eye(3), np.zeros(3), crop=(0, 0, 64, 64), background=bg,
                           return_transmittance=True)
    img = img.numpy().astype(np.float64)
    return (col.linear_to_srgb(img) if linear else img), 1.0 - T.numpy()


def test_linear_compositing_keeps_the_light_of_a_red_edge_over_turf():
    """At a splat's soft edge the pixel is part kit, part turf. Composited in linear light its luminance is the
    coverage-weighted mix of the two lights; composited on the encoded values it is darker than both ends
    would suggest -- the dark fringe round every player and numeral of the gamma render."""
    out_lin, a = _edge_render(KC_RED, TURF, linear=True)
    out_gam, a2 = _edge_render(KC_RED, TURF, linear=False)
    assert np.allclose(a, a2)
    ring = (a > 0.3) & (a < 0.7)
    assert ring.sum() > 20
    y_fg, y_bg = _luminance(col.srgb_to_linear(np.array(KC_RED))), _luminance(col.srgb_to_linear(np.array(TURF)))
    want = a[ring] * y_fg + (1 - a[ring]) * y_bg
    y_lin = _luminance(col.srgb_to_linear(out_lin[ring]))
    y_gam = _luminance(col.srgb_to_linear(np.clip(out_gam[ring], 0, 1)))
    assert np.allclose(y_lin, want, rtol=1e-3, atol=1e-5)
    assert np.all(y_gam < want) and np.mean(1 - y_gam / want) > 0.05
