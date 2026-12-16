"""Differentiable torch splatter over GaussianBatch (compositing.splat_torch)."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nfl_gsplat.compositing import splat_torch as st  # noqa: E402
from nfl_gsplat.compositing.merge_ply import batch_from_arrays  # noqa: E402
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at  # noqa: E402

W, H = 160, 120


def _camera():
    K = intrinsics(W, H, fov_deg=40.0)
    R, t = look_at(np.array([0.0, -8.0, 3.0]), np.array([0.0, 0.0, 1.0]))
    return K, R, t


def _batch(xyz, colours, sigma=0.15, opacity=0.95):
    n = len(xyz)
    rot = np.tile([1.0, 0.0, 0.0, 0.0], (n, 1)).astype(np.float32)
    scale = np.full((n, 3), np.log(sigma), np.float32)
    opac = np.full(n, np.log(opacity / (1 - opacity)), np.float32)
    sh = ((np.asarray(colours, np.float32) - 0.5) / st.SH_C0)[:, :, None]
    return batch_from_arrays(np.asarray(xyz, np.float32), rot, scale, opac, sh)


def _pix(K, R, t, X):
    q = K @ (R @ np.asarray(X, float) + t)
    return q[:2] / q[2]


def test_projection_matches_the_pinhole_and_a_lone_gaussian_peaks_there():
    K, R, t = _camera()
    X = np.array([0.4, 0.2, 1.0])
    batch = _batch([X], [[1.0, 0.0, 0.0]])
    scene = st.SceneParams.from_batch(batch)
    means2d, cov2d, depth = st.project(scene, K, R, t)
    u, v = _pix(K, R, t, X)
    assert np.allclose(means2d[0].numpy(), [u, v], atol=1e-3)
    assert depth[0] > 0
    img = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0))
    r = img[..., 0].detach().numpy()
    pv, pu = np.unravel_index(np.argmax(r), r.shape)
    assert abs(pu - u) <= 1.0 and abs(pv - v) <= 1.0, (pu, pv, u, v)
    assert r.max() > 0.5 and img[..., 1].max() < 1e-6      # red only


def test_nearer_gaussian_occludes_the_farther_one():
    K, R, t = _camera()
    cam_centre = -R.T @ t
    X_far = np.array([0.0, 0.0, 1.0])
    X_near = cam_centre + 0.7 * (X_far - cam_centre)           # on the same ray
    batch = _batch([X_far, X_near], [[0.0, 1.0, 0.0], [1.0, 0.0, 0.0]], opacity=0.99)
    scene = st.SceneParams.from_batch(batch)
    img = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0))
    u, v = _pix(K, R, t, X_far)
    px = img[int(round(v)), int(round(u))].detach().numpy()
    assert px[0] > 0.9 and px[1] < 0.05, px                 # red wins in front


def test_gradients_reach_colour_scale_and_opacity():
    K, R, t = _camera()
    xyz = np.random.default_rng(0).normal(scale=0.3, size=(20, 3)) + [0, 0, 1]
    batch = _batch(xyz, np.random.default_rng(1).uniform(size=(20, 3)))
    scene = st.SceneParams.from_batch(batch, requires_grad=True)
    img = st.render(scene, K, R, t, crop=(40, 20, 80, 80))
    target = torch.zeros_like(img)
    loss = (img - target).abs().mean()
    loss.backward()
    for name in ("colour", "log_scale_mult", "opacity_logit"):
        g = getattr(scene, name).grad
        assert g is not None and torch.isfinite(g).all() and g.abs().sum() > 0, name


def test_crop_offset_renders_the_same_pixels():
    K, R, t = _camera()
    batch = _batch([[0.2, 0.0, 1.0]], [[0.2, 0.6, 0.9]])
    scene = st.SceneParams.from_batch(batch)
    full = st.render(scene, K, R, t, crop=(0, 0, W, H))
    part = st.render(scene, K, R, t, crop=(50, 30, 40, 40))
    assert torch.allclose(full[30:70, 50:90], part, atol=1e-5)


def test_to_batch_round_trips_and_applies_the_fit():
    K, R, t = _camera()
    batch = _batch([[0.0, 0.0, 1.0], [0.3, 0.0, 1.2]], [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]])
    scene = st.SceneParams.from_batch(batch)
    with torch.no_grad():
        scene.colour[0] = torch.tensor([0.9, 0.1, 0.1])
        scene.log_scale_mult[1] = np.log(2.0)
    out = scene.to_batch()
    assert np.allclose(out.xyz, batch.xyz)
    assert np.allclose(0.5 + st.SH_C0 * out.sh[0, :, 0], [0.9, 0.1, 0.1], atol=1e-6)
    assert np.allclose(np.exp(out.scale[1]), 2.0 * np.exp(batch.scale[1]), atol=1e-6)
    assert np.allclose(out.opacity, batch.opacity, atol=1e-6)


def test_a_dense_opaque_plane_renders_flat():
    # Millions of pairs per frame: the running log-transmittance sum reaches
    # tens of millions, where float32 resolves to ~4 and the per-pixel
    # difference turned into salt-and-pepper (every body, the whole field,
    # 2026-09-04). A dense uniform plane must come out uniform.
    K, R, t = _camera()
    n = 300_000
    rng = np.random.default_rng(0)
    xyz = np.column_stack([rng.uniform(-3, 3, n), rng.uniform(-3, 3, n), np.zeros(n)])
    batch = _batch(xyz, np.tile([0.8, 0.2, 0.1], (n, 1)), sigma=0.03, opacity=0.99)
    scene = st.SceneParams.from_batch(batch, device="cpu")
    img = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0))
    interior = img[80:115, 40:120]                            # the plane fills rows 70 and below
    assert interior.mean(dim=(0, 1))[0] > 0.7
    assert interior.std(dim=(0, 1)).max() < 0.02, interior.std(dim=(0, 1))



# --- antialias: Mip-Splatting's 2-D filter (Yu et al., CVPR 2024, eq. 9) -----------------------------------------


def _lone(sigma, opacity=0.9, X=(0.1, 0.0, 1.0), requires_grad=False):
    batch = _batch([list(X)], [[1.0, 1.0, 1.0]], sigma=sigma, opacity=opacity)
    return st.SceneParams.from_batch(batch, requires_grad=requires_grad)


def test_antialias_off_is_the_default_and_bit_identical():
    K, R, t = _camera()
    xyz = np.random.default_rng(2).normal(scale=0.4, size=(50, 3)) + [0, 0, 1]
    batch = _batch(xyz, np.random.default_rng(3).uniform(size=(50, 3)), sigma=0.02)
    scene = st.SceneParams.from_batch(batch)
    a = st.render(scene, K, R, t, crop=(0, 0, W, H))
    b = st.render(scene, K, R, t, crop=(0, 0, W, H), antialias=False)
    assert torch.equal(a, b)
    three = st.project(scene, K, R, t)
    four = st.project(scene, K, R, t, return_aa=True)
    assert len(three) == 3 and len(four) == 4
    for x, y in zip(three, four[:3]):
        assert torch.equal(x, y)
    comp = four[3]
    assert (comp > 0).all() and (comp <= 1).all()
    c = st.render(scene, K, R, t, crop=(0, 0, W, H), antialias=True)
    assert not torch.equal(a, c)                              # 0.02 m is under a pixel here: the filter acts


def test_antialias_leaves_a_gaussian_much_larger_than_a_pixel_nearly_unchanged():
    K, R, t = _camera()
    scene = _lone(0.15)                                       # ~4 px
    a = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0))
    b = st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0), antialias=True)
    assert (a - b).abs().max() < 0.03
    assert abs(float(a.sum() / b.sum()) - 1.0) < 0.03


def test_antialias_keeps_a_sub_pixel_gaussians_integrated_coverage():
    """White over black, one Gaussian: each pixel is its alpha, so the image's sum is the footprint's integral,
    ``opacity * 2 pi sqrt(det S)`` with ``S`` the undilated 2-D covariance."""
    K, R, t = _camera()
    opacity = 0.9
    scene = _lone(0.009, opacity=opacity)                     # ~0.25 px
    _m, cov, _d, comp = st.project(scene, K, R, t, return_aa=True)
    raw = cov[0] - st.PIXEL_EPS * torch.eye(2)
    sig = torch.sqrt(torch.linalg.eigvalsh(raw))
    assert float(sig.max()) < 0.4, sig                       # under half a pixel
    true = opacity * 2 * np.pi * float(torch.sqrt(torch.det(raw)))
    bg = (0.0, 0.0, 0.0)
    plain = float(st.render(scene, K, R, t, crop=(0, 0, W, H), background=bg)[..., 0].sum())
    aa = float(st.render(scene, K, R, t, crop=(0, 0, W, H), background=bg, antialias=True)[..., 0].sum())
    assert abs(aa / true - 1.0) < 0.1, (aa, true)            # ALPHA_CUT trims a few % of the tail
    assert plain > 3.0 * true, (plain, true)                  # the dilation alone inflates it
    assert abs(float(comp[0]) - float(torch.sqrt(torch.det(raw) / torch.det(cov[0])))) < 1e-5


def test_antialias_gradients_reach_colour_scale_and_opacity():
    K, R, t = _camera()
    xyz = np.random.default_rng(0).normal(scale=0.3, size=(20, 3)) + [0, 0, 1]
    batch = _batch(xyz, np.random.default_rng(1).uniform(size=(20, 3)), sigma=0.02)
    scene = st.SceneParams.from_batch(batch, requires_grad=True)
    img = st.render(scene, K, R, t, crop=(40, 20, 80, 80), antialias=True)
    img.abs().mean().backward()
    for name in ("colour", "log_scale_mult", "opacity_logit"):
        g = getattr(scene, name).grad
        assert g is not None and torch.isfinite(g).all() and g.abs().sum() > 0, name


def test_antialias_scale_gradient_carries_the_compensation():
    """A sub-pixel Gaussian's coverage grows with its area under the filter (comp ~ sqrt det S), while without it
    the dilation hides most of the growth: d(coverage)/d(log scale) is larger with antialias."""
    K, R, t = _camera()
    grads = []
    for aa in (False, True):
        scene = _lone(0.009, requires_grad=True)
        st.render(scene, K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0), antialias=aa).sum().backward()
        g = scene.log_scale_mult.grad
        assert torch.isfinite(g).all()
        cov = float(st.render(_lone(0.009), K, R, t, crop=(0, 0, W, H), background=(0.0, 0.0, 0.0),
                              antialias=aa).sum())
        grads.append(float(g[0]) / cov)                     # relative: d log(coverage) / d log(scale)
    assert grads[1] > 1.5 * grads[0] and grads[1] > 1.5, grads
