"""compositing.frame_renderer: 05k's one switch between splat_torch and gsplat."""
import sys
import types

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nfl_gsplat.compositing import frame_renderer as fr  # noqa: E402
from nfl_gsplat.compositing import render_gsplat as rg  # noqa: E402
from nfl_gsplat.compositing import splat_torch as st  # noqa: E402
from nfl_gsplat.compositing.merge_ply import batch_from_arrays  # noqa: E402
from nfl_gsplat.compositing.mesh_to_gaussians import merge  # noqa: E402
from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at  # noqa: E402
from nfl_gsplat.errors import SetupError  # noqa: E402

W, H = 64, 48


def _rand(n, seed, centre=(0.0, 0.0, 1.0)):
    rng = np.random.default_rng(seed)
    return batch_from_arrays((rng.normal(scale=0.3, size=(n, 3)) + centre).astype(np.float32),
                             rng.normal(size=(n, 4)).astype(np.float32),
                             np.log(rng.uniform(0.01, 0.08, size=(n, 3))).astype(np.float32),
                             rng.normal(size=n).astype(np.float32) + 1,
                             rng.normal(size=(n, 3, 1)).astype(np.float32))


def _camera():
    K = intrinsics(W, H, fov_deg=45.0)
    R, t = look_at(np.array([0.5, -4.0, 1.8]), np.array([0.0, 0.0, 1.0]))
    return K, R, t


def test_torch_backend_draws_what_05k_drew_before():
    """static + per-frame parts == splat_torch.render of the merged scene, bit for bit."""
    field, body_a, body_b = _rand(200, 0, (0, 0, 0.6)), _rand(80, 1), _rand(60, 2)
    K, R, t = _camera()
    bg = (0.06, 0.06, 0.08)
    with torch.no_grad():
        before = st.render(st.SceneParams.from_batch(merge([field, body_a, body_b]), device="cpu"),
                           K, R, t, crop=(0, 0, W, H), background=bg)
    renderer = fr.FrameRenderer("torch", device="cpu", static=field)
    assert renderer.rasterize_mode == "classic"
    after = renderer.render([body_a, None, body_b], K, R, t, W, H, background=bg)
    assert torch.equal(before, after)
    only_field = renderer.render([], K, R, t, W, H, background=bg)
    with torch.no_grad():
        want = st.render(st.SceneParams.from_batch(field), K, R, t, crop=(0, 0, W, H), background=bg)
    assert torch.equal(only_field, want)


def test_torch_backend_antialiased_and_eps_reach_the_splatter():
    field, body = _rand(50, 3), _rand(40, 4)
    K, R, t = _camera()
    r = fr.FrameRenderer("torch", device="cpu", rasterize_mode="antialiased", eps2d=0.1, static=[field])
    got = r.render([body], K, R, t, W, H)
    with torch.no_grad():
        want = st.render(st.SceneParams.from_batch(merge([field, body])), K, R, t, crop=(0, 0, W, H),
                         background=(0.0, 0.0, 0.0), rasterize_mode="antialiased", eps2d=0.1)
    assert torch.equal(got, want)


def test_resolve_defaults_and_refusals(monkeypatch):
    assert fr.resolve("torch", "cpu") == "classic"
    assert fr.resolve("torch", "cpu", "antialiased", 0.1) == "antialiased"
    with pytest.raises(ValueError, match="backend"):
        fr.resolve("opengl", "cuda")
    with pytest.raises(ValueError, match="rasterize_mode"):
        fr.resolve("torch", "cpu", "mip")
    with pytest.raises(ValueError, match="CUDA only"):
        fr.resolve("gsplat", "cpu")
    monkeypatch.setitem(sys.modules, "gsplat", None)
    with pytest.raises(SetupError, match="prebuilt wheel"):
        fr.resolve("gsplat", "cuda")
    with pytest.raises(ValueError, match="nothing to render"):
        fr.FrameRenderer("torch", device="cpu").render([], *_camera(), W, H)


def test_gsplat_backend_sends_static_and_frame_gaussians_in_one_call(monkeypatch):
    calls = []

    def rasterization(**kw):
        calls.append(kw)
        return (torch.zeros(1, kw["height"], kw["width"], 3), torch.zeros(1, kw["height"], kw["width"], 1), {})

    pkg = types.ModuleType("gsplat")
    pkg.rasterization = rasterization
    backend = types.ModuleType("gsplat.cuda._backend")
    backend._C = object()
    monkeypatch.setitem(sys.modules, "gsplat", pkg)
    monkeypatch.setitem(sys.modules, "gsplat.cuda", types.ModuleType("gsplat.cuda"))
    monkeypatch.setitem(sys.modules, "gsplat.cuda._backend", backend)
    monkeypatch.setattr(rg, "require_cuda", lambda device: None)
    field, body = _rand(30, 5), _rand(7, 6)
    r = fr.FrameRenderer("gsplat", device="cpu", static=field)
    assert r.rasterize_mode == "antialiased"
    K, R, t = _camera()
    img = r.render([body], K, R, t, W, H, background=(0.1, 0.2, 0.3))
    assert calls[-1]["means"].shape == (37, 3) and calls[-1]["rasterize_mode"] == "antialiased"
    assert torch.allclose(img, torch.tensor([0.1, 0.2, 0.3]).expand(H, W, 3))
