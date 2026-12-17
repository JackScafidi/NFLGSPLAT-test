"""A small differentiable Gaussian splatter in pure torch, for fitting appearance.

WHY. The photometric fit (docs/DESIGN_photometric_appearance.md) needs a
renderer that gives gradients to each Gaussian's colour, extent and opacity.
``gsplat`` from plain ``pip install gsplat`` JIT-compiles its CUDA kernels and
needs a CUDA toolkit, which the PC lacks (a prebuilt wheel avoids that:
``compositing.render_gsplat``); the CPU preview splatter is not
differentiable. Bodies are small on the footage (120-160 px), so a sparse
per-crop splatter is enough: no tiles, no custom kernels.

WHAT. EWA splatting as in 3D Gaussian Splatting: each Gaussian's 3-D covariance
``R S S^T R^T`` is pushed through the camera's rotation and the projection's
Jacobian to a 2-D covariance, then composited front to back over the pixels of a
crop, ``C = sum_i T_i a_i c_i``, ``T_i = prod_{j<i} (1 - a_j)``. Gaussians are
processed in depth order in chunks so memory is ``pixels x chunk``.

WHAT IS OPTIMISED. Colour (linear RGB), a per-Gaussian log scale multiplier
and the opacity logit. Positions and orientations stay bound to the body: the
pose stage owns geometry (design decision, not a limitation of the maths).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch

from nfl_gsplat.compositing.merge_ply import GaussianBatch, batch_from_arrays

SH_C0 = 0.28209479177387814
# 3DGS's low-pass: 0.3 px^2 added to every 2-D covariance so a Gaussian
# thinner than a pixel still touches one. In "classic" mode nothing pays for
# the extra area, so a splat of 2-D variance s^2 integrates to
# opacity * 2 pi (s^2 + 0.3): a 1-px splat gains 30 % coverage and thin limbs
# bloat (Mip-Splatting, Yu et al. CVPR 2024, sec. 4). "antialiased" scales
# opacity by sqrt(det(S) / det(S + eps I)), their eq. 10 2-D Mip filter, which
# keeps the integral at opacity * 2 pi s^2 (gsplat's rasterize_mode of the
# same name).
PIXEL_EPS = 0.3
RASTERIZE_MODES = ("classic", "antialiased")
MIN_DEPTH = 0.1
ALPHA_MAX = 0.99
ALPHA_CUT = 1.0 / 255.0
# A Gaussian is evaluated within this many standard deviations of its
# centre (3DGS uses 3), never beyond MAX_WINDOW_PX pixels.
WINDOW_SIGMAS = 3.0
MAX_WINDOW_PX = 40


@dataclass
class SceneParams:
    xyz: torch.Tensor              # [N, 3], fixed
    rot: torch.Tensor              # [N, 4] wxyz, fixed
    log_scale: torch.Tensor        # [N, 3], fixed base
    colour: torch.Tensor           # [N, 3] linear RGB, learnable
    log_scale_mult: torch.Tensor   # [N], learnable
    opacity_logit: torch.Tensor    # [N], learnable
    sh_k: int = 1

    @classmethod
    def from_batch(cls, batch: GaussianBatch, *, requires_grad: bool = False,
                   device: str | torch.device = "cpu") -> "SceneParams":
        dev = torch.device(device)
        f = lambda a: torch.as_tensor(np.asarray(a, np.float32), device=dev)  # noqa: E731
        colour = 0.5 + SH_C0 * f(batch.sh[:, :, 0])
        n = batch.num_gaussians
        scene = cls(xyz=f(batch.xyz), rot=f(batch.rot), log_scale=f(batch.scale),
                    colour=colour.clone(), log_scale_mult=torch.zeros(n, device=dev),
                    opacity_logit=f(batch.opacity).clone(), sh_k=int(batch.sh.shape[-1]))
        if requires_grad:
            for name in ("colour", "log_scale_mult", "opacity_logit"):
                getattr(scene, name).requires_grad_(True)
        return scene

    def to_batch(self) -> GaussianBatch:
        n = self.xyz.shape[0]
        sh = np.zeros((n, 3, self.sh_k), np.float32)
        sh[:, :, 0] = ((self.colour.detach().cpu().numpy() - 0.5) / SH_C0)
        scale = (self.log_scale + self.log_scale_mult[:, None]).detach().cpu().numpy()
        return batch_from_arrays(self.xyz.cpu().numpy().astype(np.float32),
                                 self.rot.cpu().numpy().astype(np.float32),
                                 scale.astype(np.float32),
                                 self.opacity_logit.detach().cpu().numpy().astype(np.float32),
                                 sh)

    def parameters(self):
        return [self.colour, self.log_scale_mult, self.opacity_logit]

    def cat(self, *others: "SceneParams | None") -> "SceneParams":
        """This scene followed by ``others`` (None or empty ones skipped), on the device.

        Equal, element for element, to ``from_batch`` of the merged batches, so
        a static part (the field) can be uploaded once and joined per frame.
        """
        parts = [self] + [o for o in others if o is not None and o.xyz.shape[0]]
        if len(parts) == 1:
            return self
        return SceneParams(*(torch.cat([getattr(p, f) for p in parts], 0)
                             for f in ("xyz", "rot", "log_scale", "colour", "log_scale_mult",
                                       "opacity_logit")), sh_k=self.sh_k)


def quat_to_rotmat(q: torch.Tensor) -> torch.Tensor:
    """``[N, 4]`` wxyz (any norm) -> ``[N, 3, 3]``."""
    q = q / q.norm(dim=1, keepdim=True).clamp_min(1e-12)
    w, x, y, z = q.unbind(1)
    return torch.stack([
        torch.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], 1),
        torch.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], 1),
        torch.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], 1),
    ], 1)


def covariance3d(scene: SceneParams) -> torch.Tensor:
    """``[N, 3, 3]`` world-frame covariance ``R S S^T R^T``."""
    Rm = quat_to_rotmat(scene.rot)
    s = torch.exp(scene.log_scale + scene.log_scale_mult[:, None])
    M = Rm * s[:, None, :]
    return M @ M.transpose(1, 2)


def check_rasterize_mode(rasterize_mode: str, eps2d: float) -> None:
    """Raise ``ValueError`` on a mode outside RASTERIZE_MODES or a bad ``eps2d``."""
    if rasterize_mode not in RASTERIZE_MODES:
        raise ValueError(f"rasterize_mode must be one of {RASTERIZE_MODES}, got {rasterize_mode!r}")
    if not np.isfinite(eps2d) or eps2d < 0:
        raise ValueError(f"eps2d must be a finite variance >= 0 (px^2), got {eps2d!r}")


def _has_dist(dist) -> bool:
    return dist is not None and (float(dist[0]) != 0.0 or float(dist[1]) != 0.0)


def project(scene: SceneParams, K, R, t, dist=None, *, rasterize_mode: str = "classic",
            eps2d: float = PIXEL_EPS, return_compensation: bool = False):
    """``(means2d [N, 2], cov2d [N, 2, 2], depth [N])`` through a pinhole camera, or
    with ``dist = (k1, k2)`` through the film's radial lens (utils.lens, OpenCV's
    convention): each mean is distorted and its covariance pushed through the
    distortion's local Jacobian too, so a film camera's render lands in the film's
    own geometry with no resample. A Gaussian past the lens's fold-over radius
    (utils.lens.max_valid_r2) gets depth -1, which :func:`render` culls: the film
    never records it, and its distorted position would fold back into the frame.

    ``cov2d`` is the projected covariance plus ``eps2d`` px^2 (the low-pass).
    With ``return_compensation`` a fourth output, ``[N]``, is the factor the
    opacity is multiplied by: ones in "classic", ``sqrt(det(S) / det(S + eps2d
    I))`` of the pre-dilation covariance ``S`` in "antialiased".
    """
    check_rasterize_mode(rasterize_mode, eps2d)
    dev = scene.xyz.device
    # K may be a tensor with gradient (the fit's principal-point shift).
    K = (K.to(dev, torch.float32) if torch.is_tensor(K)
         else torch.as_tensor(np.asarray(K, np.float32), device=dev))
    Rc = torch.as_tensor(np.asarray(R, np.float32), device=dev)
    tc = torch.as_tensor(np.asarray(t, np.float32), device=dev).reshape(3)
    Xc = scene.xyz @ Rc.T + tc                                  # [N, 3]
    z = Xc[:, 2].clamp_min(MIN_DEPTH)
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]
    Sigma_c = Rc @ covariance3d(scene) @ Rc.T                   # [N, 3, 3]
    if _has_dist(dist):
        uv, cov2d, depth = _project_distorted(Xc, z, fx, fy, cx, cy, Sigma_c, float(dist[0]), float(dist[1]))
        return _dilate(uv, cov2d, depth, z, rasterize_mode, eps2d, return_compensation, dev)
    u = fx * Xc[:, 0] / z + cx
    v = fy * Xc[:, 1] / z + cy
    zero = torch.zeros_like(z)
    J = torch.stack([
        torch.stack([fx / z, zero, -fx * Xc[:, 0] / (z * z)], 1),
        torch.stack([zero, fy / z, -fy * Xc[:, 1] / (z * z)], 1),
    ], 1)                                                       # [N, 2, 3]
    cov2d = J @ Sigma_c @ J.transpose(1, 2)
    return _dilate(torch.stack([u, v], 1), cov2d, Xc[:, 2], z, rasterize_mode, eps2d, return_compensation, dev)


def _dilate(means2d, raw, depth, z, rasterize_mode, eps2d, return_compensation, dev):
    """project's tail, shared by the pinhole and the lens branch: the ``eps2d`` low-pass on the
    covariance and, with ``return_compensation``, the opacity factor of ``rasterize_mode``."""
    cov2d = raw + eps2d * torch.eye(2, device=dev)
    if not return_compensation:
        return means2d, cov2d, depth
    if rasterize_mode == "classic":
        comp = torch.ones_like(z)
    else:
        det_raw = raw[:, 0, 0] * raw[:, 1, 1] - raw[:, 0, 1] * raw[:, 1, 0]
        det_dil = (cov2d[:, 0, 0] * cov2d[:, 1, 1] - cov2d[:, 0, 1] * cov2d[:, 1, 0]).clamp_min(1e-10)
        # clamp at 1e-12, not gsplat's 0: sqrt's gradient is infinite at 0 and
        # an edge-on disc has det(S) ~ 0; the floor changes opacity by <= 1e-6.
        comp = torch.sqrt((det_raw / det_dil).clamp_min(1e-12))
    return means2d, cov2d, depth, comp


def window_radius(a, b, d):
    """Pixel half-width of the square window around a 2-D Gaussian with covariance
    ``[[a, b], [b, d]]``: the larger half-side of the bounding box of its
    WINDOW_SIGMAS ellipse, ``WINDOW_SIGMAS * sqrt(max(a, d))`` (the box of the
    ellipse ``x^T S^-1 x = k^2`` has half-sides ``k sqrt(a)`` and ``k sqrt(d)``,
    whatever its rotation). At most MAX_WINDOW_PX, at least 1."""
    r = torch.ceil(WINDOW_SIGMAS * torch.sqrt(torch.clamp(torch.maximum(a, d), min=1e-6)))
    return r.clamp(1, MAX_WINDOW_PX)


def _project_distorted(Xc, z, fx, fy, cx, cy, Sigma_c, k1: float, k2: float):
    """:func:`project`'s lens branch. Normalised ``x = X/Z``, ``s = 1 + k1 r^2 + k2 r^4``,
    ``x_d = s x``; the Jacobian of ``x_d`` in ``x`` is ``s I + 2 (k1 + 2 k2 r^2) x x^T``,
    chained between the pinhole's ``d x / d X`` and the focal lengths."""
    from nfl_gsplat.utils.lens import max_valid_r2

    x = Xc[:, 0] / z
    y = Xc[:, 1] / z
    r2 = x * x + y * y
    s = 1.0 + k1 * r2 + k2 * r2 * r2
    ds = 2.0 * (k1 + 2.0 * k2 * r2)                             # d s / d x = ds * x
    u = fx * (s * x) + cx
    v = fy * (s * y) + cy
    D = torch.stack([torch.stack([s + ds * x * x, ds * x * y], 1),
                     torch.stack([ds * x * y, s + ds * y * y], 1)], 1)      # [N, 2, 2]
    zero = torch.zeros_like(z)
    Jn = torch.stack([torch.stack([1.0 / z, zero, -x / z], 1),
                      torch.stack([zero, 1.0 / z, -y / z], 1)], 1)          # [N, 2, 3]
    F = torch.stack([fx, fy]).reshape(1, 2, 1)
    J = F * (D @ Jn)
    cov2d = J @ Sigma_c @ J.transpose(1, 2)
    depth = Xc[:, 2]
    lim = max_valid_r2(k1, k2)
    if np.isfinite(lim):
        depth = torch.where(r2.detach() <= lim, depth, torch.full_like(depth, -1.0))
    return torch.stack([u, v], 1), cov2d, depth


def render(scene: SceneParams, K, R, t, *, crop, background=(0.10, 0.12, 0.14),
           chunk: int = 2048, return_transmittance: bool = False,
           rasterize_mode: str = "classic", eps2d: float = PIXEL_EPS, dist=None):
    """``[h, w, 3]`` linear RGB of the crop ``(x0, y0, w, h)``, differentiable
    in colour, scale multiplier and opacity. Pixel ``(i, j)`` of the crop is
    image coordinate ``(x0 + j, y0 + i)``. ``background`` is an RGB triple or
    an ``[h, w, 3]`` image the body is composited over (the fit passes the
    frame crop itself, so uncovered pixels cost nothing). ``dist = (k1, k2)``
    renders in a film camera's distorted geometry (:func:`project`); give it
    whenever the render is compared with or laid over that camera's film, and
    None (a pinhole) for a virtual camera.

    ``rasterize_mode`` "classic" (3DGS: ``eps2d`` px^2 added to every 2-D
    covariance, opacity untouched) or "antialiased" (the same dilation with the
    opacity scaled so each splat's integral is unchanged; see PIXEL_EPS).
    Mip-Splatting used ``eps2d`` 0.1, about one pixel's variance.

    Sparse throughout: a Gaussian contributes only to the pixels within
    WINDOW_SIGMAS of its centre, the (pixel, Gaussian) pairs are sorted by
    pixel then depth, and the front-to-back transmittance is a segmented
    cumulative sum of ``log(1 - alpha)`` per pixel. A dense pixels x
    Gaussians pass was 226M entries for a 10k-vertex body in a 120x180 crop
    and took 0.3-0.5 s per render; the pairs number about 500k.
    """
    x0, y0, w, h = [int(v) for v in crop]
    dev = scene.xyz.device
    means, cov, depth, comp = project(scene, K, R, t, rasterize_mode=rasterize_mode, eps2d=eps2d,
                                      return_compensation=True, dist=dist)
    keep = depth > MIN_DEPTH
    order = torch.argsort(depth[keep])
    idx = torch.nonzero(keep, as_tuple=True)[0][order]       # depth rank == position
    means, cov = means[idx], cov[idx]
    colour = scene.colour[idx].clamp(0.0, 1.0)
    opacity = torch.sigmoid(scene.opacity_logit[idx])
    if rasterize_mode == "antialiased":
        opacity = opacity * comp[idx]
    n_g = means.shape[0]
    n_px = w * h

    a, b, c, d = cov[:, 0, 0], cov[:, 0, 1], cov[:, 1, 0], cov[:, 1, 1]
    det = (a * d - b * c).clamp_min(1e-8)
    inv = torch.stack([torch.stack([d, -b], 1), torch.stack([-c, a], 1)], 1) / det[:, None, None]
    radius = window_radius(a, b, d).detach()                             # window size only

    # Gaussians that lie wholly outside the crop add no pair: drop them before
    # building windows (a 1080p field keeps ~1/3 of its 0.4M texels).
    with torch.no_grad():
        cx, cy = means[:, 0].detach(), means[:, 1].detach()
        near = ((cx + radius >= x0 - 0.5) & (cx - radius <= x0 + w - 0.5)
                & (cy + radius >= y0 - 0.5) & (cy - radius <= y0 + h - 0.5))
        cand = torch.nonzero(near, as_tuple=True)[0]
        # Chunks of similar radius: one wide Gaussian no longer sizes the
        # window of the 2047 small ones sharing its chunk (each chunk costs
        # chunk x (2r+1)^2 evaluations).
        cand = cand[torch.argsort(radius[cand], stable=True)]

    # (pixel, gaussian, alpha) pairs inside the windows, built per chunk of
    # Gaussians so the window tensors stay small.
    pix_l, g_l, alpha_l = [], [], []
    for s0 in range(0, int(cand.numel()), chunk):
        sel = cand[s0:s0 + chunk]                                         # depth ranks
        m, iv = means[sel], inv[sel]
        r = int(radius[sel[-1]])                                          # the chunk's largest
        offs = torch.arange(-r, r + 1, device=dev, dtype=torch.float32)
        oy, ox = torch.meshgrid(offs, offs, indexing="ij")
        offsets = torch.stack([ox.reshape(-1), oy.reshape(-1)], 1)      # [Wn, 2]
        pix = torch.round(m)[:, None, :] + offsets[None, :, :]          # [c, Wn, 2]
        dlt = pix - m[:, None, :]
        power = -0.5 * torch.einsum("cwi,cij,cwj->cw", dlt, iv, dlt)
        alpha_w = (opacity[sel, None] * torch.exp(power)).clamp(max=ALPHA_MAX)
        col = (pix[..., 0] - x0).long()
        row = (pix[..., 1] - y0).long()
        inside = (col >= 0) & (col < w) & (row >= 0) & (row < h) & (alpha_w >= ALPHA_CUT)
        gidx = sel[:, None].expand(-1, offsets.shape[0])
        pix_l.append((row * w + col)[inside])
        g_l.append(gidx[inside])
        alpha_l.append(alpha_w[inside])
    bg = (background.to(dev, torch.float32) if torch.is_tensor(background)
          else torch.as_tensor(np.asarray(background, np.float32), device=dev))
    bg = bg.reshape(-1, 3) if bg.ndim == 3 else bg[None, :].expand(n_px, 3)
    if not pix_l or sum(int(t_.numel()) for t_ in pix_l) == 0:
        empty = bg.reshape(h, w, 3).clone()
        return (empty, torch.ones(h, w, device=dev)) if return_transmittance else empty
    pidx = torch.cat(pix_l)
    gidx = torch.cat(g_l)
    alpha = torch.cat(alpha_l)

    # Sort by pixel, then depth (gidx is already the depth rank).
    key = pidx * n_g + gidx
    order = torch.argsort(key)
    pidx, gidx, alpha = pidx[order], gidx[order], alpha[order]
    log_t = torch.log1p(-alpha)                                          # log(1 - a)
    # The running sum spans every pair of the frame: at opacity 0.99 each
    # adds -4.6 and a 1080p frame has millions of pairs, so it reaches
    # tens of millions, where float32 resolves to ~4. The per-pixel
    # difference below was then noise of order units -- every body and
    # the field rendered as per-pixel salt-and-pepper, worse with more
    # overlap (measured 2026-09-04). Summed in float64.
    cs = torch.cumsum(log_t.double(), 0)
    excl = cs - log_t.double()                                           # exclusive
    _vals, counts = torch.unique_consecutive(pidx, return_counts=True)
    starts = torch.cumsum(counts, 0) - counts
    seg_start = torch.repeat_interleave(starts, counts)
    t_prev = torch.exp((excl - excl[seg_start]).float())                 # transmittance before
    contrib = (t_prev * alpha)[:, None] * colour[gidx]
    C = torch.zeros(n_px, 3, device=dev).index_add(0, pidx, contrib)
    log_T = torch.zeros(n_px, device=dev).index_add(0, pidx, log_t)
    T = torch.exp(log_T)
    out = C + T[:, None] * bg
    if return_transmittance:
        return out.reshape(h, w, 3), T.reshape(h, w)
    return out.reshape(h, w, 3)
