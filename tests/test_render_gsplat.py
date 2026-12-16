"""compositing.render_gsplat against a fake ``gsplat`` (CPU), and against splat_torch on the GPU."""
import sys
import types

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nfl_gsplat.compositing import render_gsplat as rg  # noqa: E402
from nfl_gsplat.compositing import splat_torch as st  # noqa: E402
from nfl_gsplat.compositing.merge_ply import batch_from_arrays  # noqa: E402
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at  # noqa: E402
from nfl_gsplat.errors import SetupError  # noqa: E402

W, H = 24, 16
RGB_OUT, ALPHA_OUT = 0.25, 0.5


def _batch(n=6, seed=0):
    rng = np.random.default_rng(seed)
    xyz = (rng.normal(scale=0.3, size=(n, 3)) + [0, 0, 1]).astype(np.float32)
    rot = rng.normal(size=(n, 4)).astype(np.float32) * 3            # deliberately not unit
    scale = np.log(rng.uniform(0.01, 0.1, size=(n, 3))).astype(np.float32)
    op = rng.normal(size=n).astype(np.float32)
    sh = rng.normal(scale=2.0, size=(n, 3, 1)).astype(np.float32)   # colours outside [0, 1] too
    return batch_from_arrays(xyz, rot, scale, op, sh)


def _camera():
    K = intrinsics(W, H, fov_deg=40.0)
    R, t = look_at(np.array([0.0, -4.0, 1.5]), np.array([0.0, 0.0, 1.0]))
    return K, R, t


@pytest.fixture
def fake_gsplat(monkeypatch):
    """A ``gsplat`` whose ``rasterization`` records its arguments and returns constants."""
    calls = []

    def rasterization(**kw):
        calls.append(kw)
        c, h, w = kw["Ks"].shape[0], kw["height"], kw["width"]
        dev = kw["means"].device
        return (torch.full((c, h, w, 3), RGB_OUT, device=dev), torch.full((c, h, w, 1), ALPHA_OUT, device=dev),
                {})

    pkg = types.ModuleType("gsplat")
    pkg.rasterization = rasterization
    cuda = types.ModuleType("gsplat.cuda")
    backend = types.ModuleType("gsplat.cuda._backend")
    backend._C = object()
    monkeypatch.setitem(sys.modules, "gsplat", pkg)
    monkeypatch.setitem(sys.modules, "gsplat.cuda", cuda)
    monkeypatch.setitem(sys.modules, "gsplat.cuda._backend", backend)
    monkeypatch.setattr(rg, "require_cuda", lambda device: None)    # the fake runs on the CPU
    return types.SimpleNamespace(calls=calls, backend=backend)


def test_render_frame_passes_splat_torch_activations_and_a_half_pixel_K(fake_gsplat):
    batch = _batch()
    K, R, t = _camera()
    scene = rg.GsplatScene.from_batch(batch, device="cpu")
    out = rg.render_frame(scene, K, R, t, W, H, (0.0, 0.0, 0.0), rasterize_mode="classic", eps2d=0.1)
    kw = fake_gsplat.calls[-1]

    Ks = kw["Ks"]
    assert Ks.shape == (1, 3, 3) and Ks.dtype == torch.float32
    want_K = K.copy()
    want_K[0, 2] += 0.5
    want_K[1, 2] += 0.5
    assert np.allclose(Ks[0].numpy(), want_K, atol=1e-5)
    vm = kw["viewmats"]
    assert vm.shape == (1, 4, 4) and vm.dtype == torch.float32
    assert np.allclose(vm[0, :3, :3].numpy(), R, atol=1e-6) and np.allclose(vm[0, :3, 3].numpy(), t, atol=1e-5)
    assert np.allclose(vm[0, 3].numpy(), [0, 0, 0, 1])

    n = batch.num_gaussians
    for name, shape in (("means", (n, 3)), ("quats", (n, 4)), ("scales", (n, 3)), ("opacities", (n,)),
                        ("colors", (n, 3))):
        assert tuple(kw[name].shape) == shape and kw[name].dtype == torch.float32, name
    assert torch.allclose(kw["quats"].norm(dim=1), torch.ones(n))
    assert np.allclose(kw["scales"].numpy(), np.exp(batch.scale), rtol=1e-6)
    assert np.allclose(kw["opacities"].numpy(), 1 / (1 + np.exp(-batch.opacity)), rtol=1e-6)
    want_rgb = np.clip(0.5 + st.SH_C0 * batch.sh[:, :, 0], 0, 1)
    assert np.allclose(kw["colors"].numpy(), want_rgb, atol=1e-6)
    assert kw["sh_degree"] is None
    assert kw["rasterize_mode"] == "classic" and kw["eps2d"] == pytest.approx(0.1)
    assert (kw["width"], kw["height"]) == (W, H)
    assert kw["near_plane"] == pytest.approx(0.1) and kw["far_plane"] == pytest.approx(rg.DEFAULT_FAR_PLANE_M)
    assert out.shape == (H, W, 3)


def test_gsplat_scene_matches_splat_torch_scene_params():
    batch = _batch()
    sp = st.SceneParams.from_batch(batch)
    gs = rg.GsplatScene.from_batch(batch, device="cpu")
    assert torch.equal(gs.colors, sp.colour.clamp(0, 1))
    assert torch.equal(gs.opacities, torch.sigmoid(sp.opacity_logit))
    assert torch.equal(gs.means, sp.xyz)
    # same rotation as splat_torch's (which normalises inside quat_to_rotmat)
    assert torch.allclose(st.quat_to_rotmat(gs.quats), st.quat_to_rotmat(sp.rot), atol=1e-6)
    two = gs.cat(rg.GsplatScene.from_batch(_batch(3, seed=1), device="cpu"), None)
    assert two.num_gaussians == batch.num_gaussians + 3
    assert gs.cat(None) is gs


def test_render_frame_composites_over_a_constant_and_an_image_background(fake_gsplat):
    scene = rg.GsplatScene.from_batch(_batch(), device="cpu")
    K, R, t = _camera()
    out = rg.render_frame(scene, K, R, t, W, H, (0.2, 0.4, 0.6))
    want = RGB_OUT + (1 - ALPHA_OUT) * np.array([0.2, 0.4, 0.6])
    assert np.allclose(out.numpy(), np.broadcast_to(want, (H, W, 3)), atol=1e-6)
    bg = np.random.default_rng(2).uniform(size=(H, W, 3)).astype(np.float32)
    out = rg.render_frame(scene, K, R, t, W, H, torch.from_numpy(bg))
    assert np.allclose(out.numpy(), RGB_OUT + (1 - ALPHA_OUT) * bg, atol=1e-6)
    out, alpha = rg.render_frame(scene, K, R, t, W, H, bg, return_alpha=True)
    assert alpha.shape == (H, W) and np.allclose(alpha.numpy(), ALPHA_OUT)
    assert fake_gsplat.calls[-1]["rasterize_mode"] == "antialiased"     # the default
    with pytest.raises(ValueError, match="background"):
        rg.render_frame(scene, K, R, t, W, H, np.zeros((H + 1, W, 3)))
    with pytest.raises(ValueError, match="rasterize_mode"):
        rg.render_frame(scene, K, R, t, W, H, rasterize_mode="mip")


def test_render_trajectory_shifts_K_by_half_a_pixel(fake_gsplat, tmp_path):
    from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose

    _K, R, t = _camera()
    intr = CameraIntrinsics(fx=30.0, fy=30.0, cx=12.0, cy=8.0, width=W, height=H)
    paths = rg.render_trajectory(_batch(), intr, [CameraPose(R=R, t=t)], tmp_path, rg.RenderConfig(),
                                 device="cpu")
    assert len(paths) == 1 and paths[0].exists()
    Ks = fake_gsplat.calls[-1]["Ks"][0]
    assert float(Ks[0, 2]) == pytest.approx(12.5) and float(Ks[1, 2]) == pytest.approx(8.5)
    assert fake_gsplat.calls[-1]["sh_degree"] == 0


def test_missing_gsplat_is_a_setup_error_naming_the_wheel_index(monkeypatch):
    monkeypatch.setitem(sys.modules, "gsplat", None)                    # import gsplat -> ImportError
    with pytest.raises(SetupError, match=r"--index-url https://docs\.gsplat\.studio/whl/pt"):
        rg.require_gsplat()
    scene = rg.GsplatScene.from_batch(_batch(), device="cpu")
    K, R, t = _camera()
    with pytest.raises(SetupError, match="prebuilt wheel"):
        rg.render_frame(scene, K, R, t, W, H)


def test_gsplat_without_kernels_is_a_setup_error(fake_gsplat):
    fake_gsplat.backend._C = None
    with pytest.raises(SetupError, match="CUDA kernels are missing"):
        rg.require_gsplat()


def test_require_cuda_refuses_the_cpu():
    with pytest.raises(ValueError, match="CUDA only"):
        rg.require_cuda("cpu")
    rg.require_cuda("cuda")
    rg.require_cuda("cuda:0")


@pytest.mark.gpu
@pytest.mark.parametrize("mode", ["classic", "antialiased"])
def test_gsplat_matches_splat_torch_on_the_gpu(mode):
    """The two backends draw the same image (only on a machine with gsplat's kernels).

    Expected differences: splat_torch evaluates within 3 sigma, gsplat within
    ~3.3 sigma (both cut alpha below 1/255), and gsplat clamps alpha at 0.999
    vs 0.99 and stops a pixel at transmittance 1e-4; opacities stay <= 0.9
    here so neither clamp nor stop bites.
    """
    if not torch.cuda.is_available():
        pytest.skip("needs CUDA")
    try:
        rg.require_gsplat()
    except SetupError as e:
        pytest.skip(str(e))
    rng = np.random.default_rng(7)
    n = 300
    xyz = (rng.normal(scale=0.4, size=(n, 3)) + [0, 0, 1]).astype(np.float32)
    rot = rng.normal(size=(n, 4)).astype(np.float32)
    scale = np.log(rng.uniform(0.004, 0.06, size=(n, 3))).astype(np.float32)
    a = rng.uniform(0.2, 0.9, size=n)
    op = np.log(a / (1 - a)).astype(np.float32)
    sh = ((rng.uniform(size=(n, 3)) - 0.5) / st.SH_C0)[:, :, None].astype(np.float32)
    batch = batch_from_arrays(xyz, rot, scale, op, sh)
    w, h = 160, 120
    K = intrinsics(w, h, fov_deg=40.0)
    R, t = look_at(np.array([0.3, -4.0, 1.6]), np.array([0.0, 0.0, 1.0]))
    bg = (0.06, 0.06, 0.08)
    with torch.no_grad():
        ref = st.render(st.SceneParams.from_batch(batch, device="cuda"), K, R, t, crop=(0, 0, w, h),
                        background=bg, rasterize_mode=mode)
        got = rg.render_frame(rg.GsplatScene.from_batch(batch, device="cuda"), K, R, t, w, h, bg,
                              rasterize_mode=mode)
    diff = (got - ref).abs()
    print(f"{mode}: mean abs {float(diff.mean()):.2e}, max abs {float(diff.max()):.2e}")
    assert float(diff.mean()) < 2e-3
    assert float(diff.max()) < 0.03
