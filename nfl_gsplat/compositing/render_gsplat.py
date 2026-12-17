"""Drive ``gsplat.rasterization``: one frame at a time (05k) or a virtual trajectory.

This module is the only place ``gsplat`` is imported in the pipeline; all
other modules operate on the :class:`GaussianBatch` numpy dataclass. Torch
and gsplat are lazy-imported so CI (CPU-only) never touches them.

Two entry points:

- :class:`GsplatScene` + :func:`render_frame`: the per-frame path 05k uses
  with ``--backend gsplat``. The scene's tensors are built once (the static
  field) and concatenated with each frame's bodies on the device; the colour,
  opacity and scale conventions are ``splat_torch``'s, so the two backends draw
  the same image (``tests/test_render_gsplat.py``, the gpu parity test).
- :func:`render_trajectory`: writes ``{out_dir}/{frame:06d}.png`` per pose and
  returns the paths (``scripts/05_render_novel_view.py``).

PIXEL CENTRES. gsplat evaluates pixel ``(x, y)`` at ``(x + 0.5, y + 0.5)``.
This repo's intrinsics are OpenCV-solved, where pixel ``(x, y)``'s centre is
the integer coordinate, as in ``splat_torch``. :func:`gsplat_K` therefore adds
0.5 px to ``cx`` and ``cy`` before every call; without it every gsplat render
sat half a pixel down and right of the footage and of splat_torch.

INSTALL. ``pip install gsplat`` ships no kernels and JIT-compiles them on first
use, which needs a CUDA toolkit; the PC has none. The prebuilt wheels do not:
``pip install gsplat --index-url https://docs.gsplat.studio/whl/pt<torch>cu<cuda>``
(e.g. ``pt24cu124`` for torch 2.4 + CUDA 12.4; wheels exist for some
Linux/Windows python, torch and CUDA combinations only; gsplat 1.6 needs torch
2.7+).
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

import numpy as np

from nfl_gsplat.compositing.merge_ply import GaussianBatch
from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose
from nfl_gsplat.utils.logging import get_logger

if TYPE_CHECKING:  # pragma: no cover
    import torch

_LOG = get_logger(__name__)

WHEEL_INDEX = "https://docs.gsplat.studio/whl/pt{torch}cu{cuda}"
DEFAULT_FAR_PLANE_M = 1000.0


@dataclass(frozen=True)
class RenderConfig:
    background_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0)
    near_plane_m: float = 0.1
    far_plane_m: float = 200.0


def _wheel_hint() -> str:
    """The prebuilt-wheel install line for this torch, or its general form."""
    form = "pip install gsplat --index-url " + WHEEL_INDEX.format(torch="<torch>", cuda="<cuda>")
    try:
        import torch  # type: ignore

        maj, minor = torch.__version__.split("+")[0].split(".")[:2]
        cuda = torch.version.cuda
    except Exception:  # noqa: BLE001 -- only the hint's wording depends on it
        return form
    if not cuda:
        return form + " (this torch has no CUDA: install a CUDA build of torch first)"
    guess = "pip install gsplat --index-url " + WHEEL_INDEX.format(torch=f"{maj}{minor}",
                                                                    cuda=cuda.replace(".", ""))
    return (f"{guess}   (form: {form}; wheels exist for some python/torch/CUDA combinations only, "
            "see https://docs.gsplat.studio/whl/)")


def require_gsplat():
    """``gsplat.rasterization``, or a SetupError naming the install line.

    Importable is not enough: a source install without a CUDA toolkit imports,
    prints "No CUDA toolkit found. gsplat will be disabled." and leaves its
    backend ``None`` (tests/test_pipeline_smoke.py). That is refused here too.
    """
    try:
        gsplat = importlib.import_module("gsplat")
        backend = importlib.import_module("gsplat.cuda._backend")
    except ImportError as e:
        raise SetupError(
            "gsplat is not installed in this environment. Install a prebuilt wheel (no CUDA toolkit "
            f"needed): {_wheel_hint()}. Or render with --backend torch "
            "(compositing.splat_torch). See nfl_gsplat/compositing/render_gsplat.py, INSTALL."
        ) from e
    if getattr(backend, "_C", None) is None:
        raise SetupError(
            "gsplat imported but its CUDA kernels are missing (a source install JIT-compiles them and "
            "found no CUDA toolkit). Reinstall from a prebuilt wheel: "
            f"pip uninstall gsplat; {_wheel_hint()}")
    return gsplat.rasterization


def _lazy_imports():
    import torch  # type: ignore

    return torch, require_gsplat()


def gsplat_K(K, *, device=None, dtype=None) -> "torch.Tensor":
    """``[3, 3]`` OpenCV intrinsics -> gsplat's (``cx``, ``cy`` + 0.5 px).

    See the module docstring, PIXEL CENTRES. ``K`` may be numpy or a tensor
    (with gradient, as in the fit's principal-point shift).
    """
    import torch  # type: ignore

    dtype = dtype or torch.float32
    Kt = (K.to(device=device, dtype=dtype) if torch.is_tensor(K)
          else torch.as_tensor(np.asarray(K, np.float64), dtype=dtype, device=device))
    shift = torch.zeros(3, 3, dtype=dtype, device=Kt.device)
    shift[0, 2] = 0.5
    shift[1, 2] = 0.5
    return Kt + shift


def _viewmat(R, t, device) -> "torch.Tensor":
    import torch  # type: ignore

    w2c = np.eye(4, dtype=np.float64)
    w2c[:3, :3] = np.asarray(R, np.float64)
    w2c[:3, 3] = np.asarray(t, np.float64).reshape(3)
    return torch.as_tensor(w2c, dtype=torch.float32, device=device)


@dataclass
class GsplatScene:
    """Post-activation tensors as ``gsplat.rasterization`` takes them.

    ``means`` ``[N, 3]``, ``quats`` ``[N, 4]`` wxyz unit, ``scales`` ``[N, 3]``
    (sigma, metres), ``opacities`` ``[N]`` in (0, 1), ``colors`` ``[N, 3]``
    linear RGB clamped to [0, 1] (passed with ``sh_degree=None``).
    """

    means: Any
    quats: Any
    scales: Any
    opacities: Any
    colors: Any

    @property
    def num_gaussians(self) -> int:
        return int(self.means.shape[0])

    @property
    def device(self):
        return self.means.device

    @classmethod
    def from_params(cls, sp) -> "GsplatScene":
        """From a ``splat_torch.SceneParams``, with splat_torch's activations.

        Not detached: gradients flow through gsplat as through splat_torch.
        """
        import torch  # type: ignore

        quats = sp.rot / sp.rot.norm(dim=1, keepdim=True).clamp_min(1e-12)
        return cls(means=sp.xyz, quats=quats,
                   scales=torch.exp(sp.log_scale + sp.log_scale_mult[:, None]),
                   opacities=torch.sigmoid(sp.opacity_logit),
                   colors=sp.colour.clamp(0.0, 1.0))

    @classmethod
    def from_batch(cls, batch: GaussianBatch, *, device="cuda") -> "GsplatScene":
        """From a GaussianBatch: colour = clamp(0.5 + SH_C0 * DC, 0, 1), as splat_torch."""
        from nfl_gsplat.compositing.splat_torch import SceneParams

        return cls.from_params(SceneParams.from_batch(batch, device=device))

    def cat(self, *others: "GsplatScene | None") -> "GsplatScene":
        """This scene followed by ``others`` (None or empty ones skipped), on the device."""
        import torch  # type: ignore

        parts = [self] + [o for o in others if o is not None and o.num_gaussians]
        if len(parts) == 1:
            return self
        return GsplatScene(*(torch.cat([getattr(p, f) for p in parts], 0)
                             for f in ("means", "quats", "scales", "opacities", "colors")))


def require_cuda(device) -> None:
    """gsplat rasterises on CUDA only: refuse anything else before the call."""
    import torch  # type: ignore

    if torch.device(device).type != "cuda":
        raise ValueError(f"the gsplat backend rasterises on CUDA only; got device {str(device)!r}. "
                         "Pass --device cuda, or render with --backend torch.")


def render_frame(scene: GsplatScene, K, R, t, width: int, height: int, background=(0.0, 0.0, 0.0), *,
                 rasterize_mode: str = "antialiased", eps2d: float = 0.3,
                 near_plane: float = 0.1, far_plane: float = DEFAULT_FAR_PLANE_M,
                 return_alpha: bool = False):
    """``[H, W, 3]`` float RGB of ``scene`` seen by the OpenCV camera ``(K, R, t)``.

    ``background`` is an RGB triple or an ``[H, W, 3]`` image (numpy or
    tensor); the result is ``rgb + (1 - alpha) * background``, as
    ``splat_torch.render``. ``rasterize_mode`` and ``eps2d`` are gsplat's
    (see ``splat_torch.PIXEL_EPS`` for what they mean). With ``return_alpha``
    also the ``[H, W]`` coverage.
    """
    import torch  # type: ignore

    from nfl_gsplat.compositing.splat_torch import check_rasterize_mode

    check_rasterize_mode(rasterize_mode, eps2d)
    rasterization = require_gsplat()
    dev = scene.device
    require_cuda(dev)
    Ks = gsplat_K(K, device=dev)[None]                                   # [1, 3, 3]
    viewmats = _viewmat(R, t, dev)[None]                                 # [1, 4, 4]
    rgb, alpha, _meta = rasterization(
        means=scene.means, quats=scene.quats, scales=scene.scales, opacities=scene.opacities,
        colors=scene.colors, viewmats=viewmats, Ks=Ks, width=int(width), height=int(height),
        near_plane=float(near_plane), far_plane=float(far_plane), eps2d=float(eps2d),
        sh_degree=None, rasterize_mode=rasterize_mode)
    rgb, alpha = rgb[0], alpha[0]                                        # [H, W, 3], [H, W, 1]
    bg = (background.to(dev, torch.float32) if torch.is_tensor(background)
          else torch.as_tensor(np.asarray(background, np.float32), device=dev))
    if bg.ndim == 1:
        bg = bg.reshape(1, 1, 3)
    elif tuple(bg.shape) != (int(height), int(width), 3):
        raise ValueError(f"background must be an RGB triple or [{height}, {width}, 3], got {tuple(bg.shape)}")
    out = rgb + (1.0 - alpha) * bg
    return (out, alpha[..., 0]) if return_alpha else out


def render_trajectory(
    batch: GaussianBatch,
    intrinsics: CameraIntrinsics,
    poses: Sequence[CameraPose],
    out_dir: Path | str,
    cfg: RenderConfig,
    *,
    device: str = "cuda:0",
) -> list[Path]:
    """Render a virtual-camera trajectory and save PNGs.

    ``intrinsics`` is shared across all frames — the virtual camera uses a
    fixed intrinsic. ``poses`` is one :class:`CameraPose` per output frame.
    Classic mode, the batch's own SH degree. K gets the half-pixel shift
    (:func:`gsplat_K`); before 2026-12-16 it was passed unchanged and every
    frame sat half a pixel off the OpenCV convention.
    """
    torch, rasterization = _lazy_imports()
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)

    xyz, rot, scale, opacity, sh = _batch_to_torch(batch, device)
    Ks = gsplat_K(intrinsics.K(), device=device)[None]                   # [1, 3, 3]

    written: list[Path] = []
    for i, pose in enumerate(poses):
        viewmat = _viewmat(pose.R, pose.t, device)[None]                 # [1, 4, 4]
        render, _alpha, _info = rasterization(
            means=xyz, quats=rot, scales=scale, opacities=opacity,
            colors=sh, viewmats=viewmat, Ks=Ks,
            width=intrinsics.width, height=intrinsics.height,
            near_plane=cfg.near_plane_m, far_plane=cfg.far_plane_m,
            sh_degree=batch.sh_degree,
        )
        img = (render[0].clamp(0, 1).cpu().numpy() * 255).astype(np.uint8)

        out = out_dir / f"{i:06d}.png"
        _save_png(out, img)
        written.append(out)
    _LOG.info(f"rendered {len(written)} frames to {out_dir}")
    return written


def _batch_to_torch(batch: GaussianBatch, device: str):
    import torch  # type: ignore
    xyz = torch.from_numpy(batch.xyz).to(device).float()
    rot = torch.from_numpy(batch.rot).to(device).float()
    # gsplat wants quaternion normalized.
    rot = rot / (rot.norm(dim=-1, keepdim=True) + 1e-12)
    scale = torch.from_numpy(np.exp(batch.scale)).to(device).float()
    opacity = torch.from_numpy(1.0 / (1.0 + np.exp(-batch.opacity))).to(device).float()
    # gsplat expects SH as [N, K, 3] (row-major in K, then channels).
    sh = torch.from_numpy(np.transpose(batch.sh, (0, 2, 1)).copy()).to(device).float()
    return xyz, rot, scale, opacity, sh


def _save_png(path: Path, img: np.ndarray) -> None:
    import imageio.v3 as iio
    iio.imwrite(str(path), img)
