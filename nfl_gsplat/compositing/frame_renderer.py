"""One rendered frame from a static scene part plus the frame's own Gaussians.

05k's frame loop calls :class:`FrameRenderer` and nothing else of either
rasteriser, so the backend is chosen in one place:

- ``torch``: ``compositing.splat_torch`` (no compiled kernels; the default,
  "classic" mode, output byte for byte as before this module existed);
- ``gsplat``: ``compositing.render_gsplat`` (CUDA kernels from a prebuilt
  wheel; "antialiased" by default).

The static part (the field) is turned into device tensors once; each frame's
bodies are converted and concatenated after it on the device. Concatenation is
element for element the same as converting the merged batch, so the torch
backend's image does not change (tests/test_frame_renderer.py).
"""
from __future__ import annotations

from typing import Sequence

from nfl_gsplat.compositing.merge_ply import GaussianBatch
from nfl_gsplat.compositing.splat_torch import PIXEL_EPS, check_rasterize_mode

BACKENDS = ("torch", "gsplat")
DEFAULT_MODE = {"torch": "classic", "gsplat": "antialiased"}


def resolve(backend: str, device, rasterize_mode: str | None = None, eps2d: float = PIXEL_EPS) -> str:
    """Check the choice before any slow work; returns the rasterize mode to use.

    Raises ``ValueError`` on an unknown backend or mode, or gsplat off CUDA;
    ``SetupError`` when gsplat is missing or has no kernels.
    """
    if backend not in BACKENDS:
        raise ValueError(f"backend must be one of {BACKENDS}, got {backend!r}")
    mode = DEFAULT_MODE[backend] if rasterize_mode is None else rasterize_mode
    check_rasterize_mode(mode, eps2d)
    if backend == "gsplat":
        from nfl_gsplat.compositing import render_gsplat as rg

        rg.require_cuda(device)
        rg.require_gsplat()
    return mode


def _real(batches) -> list[GaussianBatch]:
    return [b for b in batches if b is not None and b.num_gaussians]


class FrameRenderer:
    """``render(dynamic, K, R, t, width, height, background)`` -> ``[H, W, 3]`` tensor."""

    def __init__(self, backend: str = "torch", *, device="cuda", rasterize_mode: str | None = None,
                 eps2d: float = PIXEL_EPS, static: GaussianBatch | Sequence[GaussianBatch] | None = None):
        self.backend = backend
        self.device = device
        self.rasterize_mode = resolve(backend, device, rasterize_mode, eps2d)
        self.eps2d = float(eps2d)
        static = [static] if isinstance(static, GaussianBatch) else list(static or [])
        parts = _real(static)
        self._static = self._convert(parts) if parts else None

    def _convert(self, batches: list[GaussianBatch]):
        from nfl_gsplat.compositing.mesh_to_gaussians import merge

        batch = merge(batches)
        if self.backend == "torch":
            from nfl_gsplat.compositing.splat_torch import SceneParams

            return SceneParams.from_batch(batch, device=self.device)
        from nfl_gsplat.compositing.render_gsplat import GsplatScene

        return GsplatScene.from_batch(batch, device=self.device)

    def scene(self, dynamic: Sequence[GaussianBatch | None] = ()):
        """The static part followed by ``dynamic``, as the backend's scene object."""
        parts = _real(dynamic)
        dyn = self._convert(parts) if parts else None
        if self._static is None:
            if dyn is None:
                raise ValueError("nothing to render: no static part and no Gaussians this frame")
            return dyn
        return self._static.cat(dyn)

    def render(self, dynamic: Sequence[GaussianBatch | None], K, R, t, width: int, height: int,
               background=(0.0, 0.0, 0.0), dist=None):
        """``[H, W, 3]`` float tensor on the device (no grad), ``background`` an RGB triple or image.
        ``dist = (k1, k2)`` renders through a film camera's lens (splat_torch.project; the torch backend only)."""
        import torch

        scene = self.scene(dynamic)
        with torch.no_grad():
            if self.backend == "torch":
                from nfl_gsplat.compositing import splat_torch as st

                return st.render(scene, K, R, t, crop=(0, 0, int(width), int(height)), background=background,
                                 rasterize_mode=self.rasterize_mode, eps2d=self.eps2d, dist=dist)
            if dist is not None and (float(dist[0]) != 0.0 or float(dist[1]) != 0.0):
                raise ValueError("the gsplat backend renders a pinhole only; render a camera with a lens "
                                 "(cameras.npz <cam>_lens or lens.json) with the torch backend, or delete lens.json.")
            from nfl_gsplat.compositing.render_gsplat import render_frame

            return render_frame(scene, K, R, t, width, height, background,
                                rasterize_mode=self.rasterize_mode, eps2d=self.eps2d)
