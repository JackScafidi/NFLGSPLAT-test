"""splat_torch's rasterize modes: classic (3DGS dilation) and antialiased (Mip-Splatting 2-D filter)."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nfl_gsplat.compositing import splat_torch as st  # noqa: E402
from nfl_gsplat.compositing.merge_ply import batch_from_arrays  # noqa: E402
from nfl_gsplat.compositing.mesh_to_gaussians import merge, mesh_to_gaussians  # noqa: E402
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at  # noqa: E402

R0, T0 = np.eye(3), np.zeros(3)


def _K(f, cx, cy):
    return np.array([[f, 0.0, cx], [0.0, f, cy], [0.0, 0.0, 1.0]])


def _lone(sigma_px, opacity, f=100.0, z=10.0):
    """One isotropic Gaussian on the optical axis whose 2-D sigma is ``sigma_px``."""
    sw = sigma_px * z / f
    return batch_from_arrays(np.array([[0.0, 0.0, z]], np.float32), np.array([[1, 0, 0, 0]], np.float32),
                             np.full((1, 3), np.log(sw), np.float32),
                             np.array([np.log(opacity / (1 - opacity))], np.float32),
                             np.zeros((1, 3, 1), np.float32))


@pytest.mark.parametrize("sigma_px", [0.5, 1.0, 3.0])
def test_compensation_is_sigma2_over_sigma2_plus_eps(sigma_px):
    sp = st.SceneParams.from_batch(_lone(sigma_px, 0.5))
    for eps in (0.1, 0.3):
        _m, cov, _d, comp = st.project(sp, _K(100.0, 32, 32), R0, T0, rasterize_mode="antialiased",
                                       eps2d=eps, return_compensation=True)
        s2 = sigma_px ** 2
        assert float(comp[0]) == pytest.approx(s2 / (s2 + eps), rel=1e-4)
        assert float(cov[0, 0, 0]) == pytest.approx(s2 + eps, rel=1e-4)
    *_, comp = st.project(sp, _K(100.0, 32, 32), R0, T0, return_compensation=True)
    assert float(comp[0]) == 1.0                                     # classic: opacity untouched


@pytest.mark.parametrize("sigma_px,opacity", [(0.5, 0.5), (1.0, 0.5), (1.0, 0.9), (3.0, 0.5)])
def test_alpha_integral_is_conserved_antialiased_and_inflated_classic(sigma_px, opacity):
    """sum(alpha) over the crop: opacity 2 pi s^2 antialiased, opacity 2 pi (s^2 + eps) classic.

    Measured 2026-12-16 within 1.7 % of both (the 1/255 alpha cut and the 3-sigma
    window drop the tails): sigma 1 px, opacity 0.5: 3.108 vs 3.142, 4.054 vs 4.084.
    """
    sp = st.SceneParams.from_batch(_lone(sigma_px, opacity))
    K = _K(100.0, 32.3, 31.8)
    got = {}
    for mode in st.RASTERIZE_MODES:
        _img, T = st.render(sp, K, R0, T0, crop=(0, 0, 64, 64), return_transmittance=True,
                            rasterize_mode=mode)
        got[mode] = float((1 - T).sum())
    s2 = sigma_px ** 2
    assert got["antialiased"] == pytest.approx(opacity * 2 * np.pi * s2, rel=0.03)
    assert got["classic"] == pytest.approx(opacity * 2 * np.pi * (s2 + st.PIXEL_EPS), rel=0.03)


def test_classic_alpha_is_the_dilated_gaussian_formula():
    """Classic: alpha = opacity exp(-d^2 / 2 (s^2 + 0.3)) where above 1/255, the 3DGS formula."""
    sigma_px, opacity = 1.2, 0.6
    sp = st.SceneParams.from_batch(_lone(sigma_px, opacity))
    cx, cy = 20.25, 19.6
    _img, T = st.render(sp, _K(100.0, cx, cy), R0, T0, crop=(0, 0, 40, 40), return_transmittance=True)
    yy, xx = np.mgrid[0:40, 0:40]
    d2 = (xx - cx) ** 2 + (yy - cy) ** 2
    want = opacity * np.exp(-0.5 * d2 / (sigma_px ** 2 + st.PIXEL_EPS))
    got = (1 - T).numpy()
    near = d2 <= (2.5 * sigma_px) ** 2                            # inside the window, above the cut
    assert np.abs(got[near] - want[near]).max() < 1e-5


def _fingerprint_scene():
    xyz = np.array([[0.0, 0.0, 1.0], [0.3, 0.1, 1.2], [-0.2, -0.1, 0.8], [0.05, 0.2, 1.1]], np.float32)
    rot = np.array([[1, 0, 0, 0], [0.9, 0.3, 0.1, 0.2], [0.7, -0.2, 0.5, 0.1], [0.6, 0.6, 0.2, -0.3]],
                   np.float32)
    scale = np.log(np.array([[0.05, 0.02, 0.01], [0.08, 0.03, 0.004], [0.004, 0.004, 0.004],
                             [0.12, 0.05, 0.02]], np.float32))
    op = np.array([2.0, 0.5, 4.0, -0.5], np.float32)
    rgb = np.array([[0.9, 0.2, 0.1], [0.1, 0.8, 0.3], [0.2, 0.3, 0.9], [0.7, 0.7, 0.1]], np.float32)
    return batch_from_arrays(xyz, rot, scale, op, ((rgb - 0.5) / st.SH_C0)[:, :, None])


def test_classic_output_is_unchanged_from_before_the_modes():
    """Values rendered by splat_torch at f50d40e (before rasterize_mode existed)."""
    K = intrinsics(48, 32, fov_deg=40.0)
    R, t = look_at(np.array([0.0, -4.0, 1.5]), np.array([0.0, 0.0, 1.0]))
    sp = st.SceneParams.from_batch(_fingerprint_scene())
    img = st.render(sp, K, R, t, crop=(0, 0, 48, 32), background=(0.0, 0.0, 0.0))
    explicit = st.render(sp, K, R, t, crop=(0, 0, 48, 32), background=(0.0, 0.0, 0.0),
                         rasterize_mode="classic", eps2d=st.PIXEL_EPS)
    assert torch.equal(img, explicit)
    a = img.numpy()
    assert np.allclose(a.sum(axis=(0, 1)), [6.3733554, 6.5265303, 3.3191965], rtol=1e-5)
    assert np.allclose(a[16, 24], [0.79652989, 0.17997199, 0.08862435], atol=1e-6)
    assert np.allclose(a[14, 28], [0.01006687, 0.03647513, 0.01221700], atol=1e-6)
    assert np.allclose(a[18, 20], [0.00219246, 0.00328868, 0.00986605], atol=1e-6)


def test_bad_mode_and_eps_fail_loudly():
    sp = st.SceneParams.from_batch(_lone(1.0, 0.5))
    with pytest.raises(ValueError, match="rasterize_mode"):
        st.render(sp, _K(100.0, 8, 8), R0, T0, crop=(0, 0, 16, 16), rasterize_mode="mip")
    with pytest.raises(ValueError, match="eps2d"):
        st.project(sp, _K(100.0, 8, 8), R0, T0, eps2d=-0.1)
    with pytest.raises(ValueError, match="eps2d"):
        st.render(sp, _K(100.0, 8, 8), R0, T0, crop=(0, 0, 16, 16), eps2d=float("nan"))


def test_antialiased_gradients_are_finite_with_an_edge_on_disc():
    """A disc seen edge-on has det(S) ~ 0, where sqrt's gradient is infinite: none may be NaN."""
    xyz = np.array([[0.0, 0.0, 10.0], [0.05, 0.0, 10.0], [0.0, 0.04, 9.5]], np.float32)
    # the first disc faces the camera; the second is turned 90 degrees about x, so its thin
    # axis lies in the image plane and it is seen edge-on (det(S) below the 1e-12 floor)
    rot = np.array([[1, 0, 0, 0], [np.cos(np.pi / 4), np.sin(np.pi / 4), 0, 0], [1, 0, 0, 0]], np.float32)
    scale = np.log(np.array([[0.02, 0.02, 1e-6], [0.02, 0.02, 1e-9], [0.01, 0.01, 0.01]], np.float32))
    batch = batch_from_arrays(xyz, rot, scale, np.zeros(3, np.float32),
                              np.ones((3, 3, 1), np.float32))
    sp = st.SceneParams.from_batch(batch, requires_grad=True)
    *_, comp = st.project(sp, _K(500.0, 16, 16), R0, T0, rasterize_mode="antialiased",
                          return_compensation=True)
    assert float(comp[1].detach()) < 1e-5                       # edge-on: all but invisible
    img = st.render(sp, _K(500.0, 16, 16), R0, T0, crop=(0, 0, 32, 32), rasterize_mode="antialiased")
    img.sum().backward()
    for name in ("colour", "log_scale_mult", "opacity_logit"):
        g = getattr(sp, name).grad
        assert g is not None and torch.isfinite(g).all(), name
    assert sp.opacity_logit.grad.abs().sum() > 0


def _cylinder(radius, length, n_theta, n_len, z):
    """A closed-sided tube along world x at depth z (the camera looks down +z)."""
    th = np.linspace(0, 2 * np.pi, n_theta, endpoint=False)
    xs = np.linspace(-length / 2, length / 2, n_len)
    V = np.array([[x, radius * np.cos(a), z + radius * np.sin(a)] for x in xs for a in th])
    F = []
    for i in range(n_len - 1):
        for j in range(n_theta):
            a, b = i * n_theta + j, i * n_theta + (j + 1) % n_theta
            c, d = (i + 1) * n_theta + j, (i + 1) * n_theta + (j + 1) % n_theta
            F += [[a, c, b], [b, c, d]]
    return V, np.array(F)


def _halfmax_width(col):
    """Sub-pixel distance between the first and last 0.5 crossings of a column's alpha."""
    above = np.nonzero(col >= 0.5)[0]
    i0, i1 = above[0], above[-1]
    lo = i0 - (col[i0] - 0.5) / (col[i0] - col[i0 - 1])
    hi = i1 + (col[i1] - 0.5) / (col[i1] - col[i1 + 1])
    return hi - lo


def limb_widths(width_px=4.0, eps2d=st.PIXEL_EPS, offsets=(0.0, 0.5)):
    """``{mode: (half-max width px, min interior alpha)}`` of a tube ``width_px`` wide on screen.

    The tube is built by mesh_to_gaussians with ~1 px vertex spacing, as a
    limb of a 150-px body; widths are averaged over the middle 30 columns and
    the given sub-pixel offsets of its axis.
    """
    f, z = 500.0, 10.0
    px = z / f
    V, F = _cylinder(width_px / 2 * px, 60 * px, max(int(round(np.pi * width_px)), 8), 61, z)
    sp = st.SceneParams.from_batch(mesh_to_gaussians(V, F, colour=(1.0, 1.0, 1.0)))
    out = {}
    for mode in st.RASTERIZE_MODES:
        ws, mins = [], []
        for off in offsets:
            _img, T = st.render(sp, _K(f, 50.0, 30.0 + off), R0, T0, crop=(0, 0, 100, 60),
                                return_transmittance=True, rasterize_mode=mode, eps2d=eps2d)
            a = (1 - T).numpy()[:, 35:65]
            ws.append(np.mean([_halfmax_width(a[:, j]) for j in range(a.shape[1])]))
            inside = np.abs(np.arange(60) - (30.0 + off)) <= width_px / 2 - 1.0
            mins.append(float(a[inside].min()))
        out[mode] = (float(np.mean(ws)), float(min(mins)))
    return out


def test_thin_limb_is_narrower_antialiased_and_has_no_holes():
    """A 4-px limb: classic 6.81 px wide, antialiased 6.37 px, no holes (measured 2026-12-16).

    Antialiasing takes back ~0.45 px of the classic dilation's ~1.3 px (eps2d 0
    draws 5.49 px); the rest of the excess over the true 4 px is the splats'
    own size (mesh_to_gaussians' 0.75 x edge sigma, ~0.85 px here), which no
    rasterize mode changes.
    """
    w = limb_widths(4.0)
    truth = 4.0
    (w_cl, min_cl), (w_aa, min_aa) = w["classic"], w["antialiased"]
    assert abs(w_aa - truth) < abs(w_cl - truth)
    assert w_cl - w_aa > 0.3
    assert min_aa >= 0.95 and min_cl >= 0.95, w


def test_scene_params_cat_equals_the_merged_batch():
    rng = np.random.default_rng(0)

    def rand(n):
        return batch_from_arrays(rng.normal(size=(n, 3)).astype(np.float32),
                                 rng.normal(size=(n, 4)).astype(np.float32),
                                 rng.normal(size=(n, 3)).astype(np.float32) - 3,
                                 rng.normal(size=n).astype(np.float32),
                                 rng.normal(size=(n, 3, 1)).astype(np.float32))

    a, b, c = rand(5), rand(3), rand(4)
    whole = st.SceneParams.from_batch(merge([a, b, c]))
    joined = st.SceneParams.from_batch(a).cat(st.SceneParams.from_batch(merge([b, c])), None)
    for f in ("xyz", "rot", "log_scale", "colour", "log_scale_mult", "opacity_logit"):
        assert torch.equal(getattr(whole, f), getattr(joined, f)), f
    lone = st.SceneParams.from_batch(a)
    assert lone.cat(None) is lone
