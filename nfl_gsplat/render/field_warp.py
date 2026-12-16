"""The field drawn as a texture through the ground homography, per pixel.

WHY. ``procedural_field.texture_to_gaussians`` turns every texel into one flat
disc of sigma half a texel. Close to the camera the discs are several pixels
apart and the background shows between their centres as a dark lattice; far
away many texels fall in one pixel and the paint aliases into moire. The field
is the plane Z = 0, so the ground point under each pixel is exact and the
texture can simply be looked up there, filtered for the pixel's footprint.

WHAT. ``H = K [r1 r2 t]`` maps ground ``(x, y, 1)`` in metres to pixels. Each
pixel ``(u, v)`` (integer coordinates, the splatter's convention: pixel
``(i, j)`` is image point ``(j, i)``) goes back through ``H^-1``. Writing
``p = H^-1 [u v 1]``, a ground point at camera depth ``d`` maps to
``p = [x y 1] / d``, so the pixel's ray meets the ground in front of the
camera exactly when ``p_z > 0``; that is the same as the world ray
``R^T K^-1 [u v 1]`` pointing down for a camera above the turf. Every other
pixel (the sky, and anything behind the camera) is "not ground".

FILTERING. The texture is box-filtered into a mip pyramid once. The Jacobian of
the pixel -> texel map gives each pixel's footprint on the texture; its larger
singular value ``s_max`` is the footprint's long axis and its smaller ``s_min``
the short one, in level-0 texels per pixel. Up to ``max_aniso`` taps are spread
along the long axis (anisotropic filtering) and each tap reads the level
``log2(max(s_max / n_taps, s_min))``, trilinearly: ``grid_sample`` bilinear on
the two neighbouring levels, blended by the fractional level. With
``max_aniso = 1`` this is plain isotropic trilinear on ``s_max``, which never
aliases but blurs grazing views across the line of sight.

COLOUR. The texture is cv2's BGR ``uint8``; the splat path turns it into RGB
``/ 255`` and stores that as the DC colour, which ``splat_torch`` reads back
unchanged (no gamma). The pyramid holds the same RGB ``/ 255`` values, so a
texel seen head-on renders the same colour on both paths.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as F

# A ray this close to parallel with the ground (``p_z`` of H^-1 [u v 1], i.e.
# 1 / depth in 1/m) is treated as not hitting it: the hit would be > 1e6 m out.
_MIN_INV_DEPTH = 1e-6


def ground_homography(K, R, t) -> np.ndarray:
    """``[3, 3]`` ``H = K [r1 r2 t]`` taking ground ``(x, y, 1)`` (metres, Z = 0)
    to homogeneous pixels ``(u w, v w, w)``, ``w`` the point's camera depth."""
    K = np.asarray(K, np.float64).reshape(3, 3)
    R = np.asarray(R, np.float64).reshape(3, 3)
    t = np.asarray(t, np.float64).reshape(3)
    return K @ np.column_stack([R[:, 0], R[:, 1], t])


@dataclass
class FieldPyramid:
    """A field texture ready to sample: RGB float mip levels, each ``[1, 3, h, w]``,
    plus where level 0 sits on the ground."""
    levels: list
    res_m: float
    x_min: float
    y_max: float
    width: int          # level-0 texels along x
    height: int         # level-0 texels along y

    @property
    def device(self):
        return self.levels[0].device


def build_pyramid(texture_bgr: np.ndarray, res_m: float, extent, *,
                  device="cpu", min_size: int = 1) -> FieldPyramid:
    """Mip pyramid of a field texture in procedural_field's layout.

    ``texture_bgr`` is ``uint8 [H, W, 3]`` BGR (cv2), column 0 at ``x_min``,
    row 0 at ``y_max`` (``_to_px``), ``res_m`` metres per texel, ``extent``
    ``(x_min, x_max, y_min, y_max)`` as ``texture_extent()`` gives it. Levels
    are 2x2 box averages; an odd edge averages only the texels it has, so level
    ``L`` texel ``i`` covers level-0 texels ``[i 2^L, (i + 1) 2^L)`` exactly.
    """
    tex = np.asarray(texture_bgr)
    if tex.ndim != 3 or tex.shape[2] != 3:
        raise ValueError(f"field texture must be [H, W, 3], got {tex.shape}")
    if tex.dtype != np.uint8:
        raise ValueError(f"field texture must be uint8 BGR (cv2), got {tex.dtype}")
    if not res_m > 0:
        raise ValueError(f"res_m must be positive, got {res_m}")
    rgb = tex[:, :, ::-1].astype(np.float32) / 255.0
    lvl = torch.from_numpy(np.ascontiguousarray(rgb)).permute(2, 0, 1)[None].to(device)
    levels = [lvl]
    while max(lvl.shape[2], lvl.shape[3]) > min_size and min(lvl.shape[2], lvl.shape[3]) > 1:
        lvl = F.avg_pool2d(lvl, 2, ceil_mode=True)
        levels.append(lvl)
    x_min, _x_max, _y_min, y_max = (float(v) for v in extent)
    return FieldPyramid(levels=levels, res_m=float(res_m), x_min=x_min, y_max=y_max,
                        width=int(tex.shape[1]), height=int(tex.shape[0]))


def pixel_ground(K, R, t, width: int, height: int, *, device="cpu"):
    """``(xy [H, W, 2], jac [H, W, 2, 2], ground [H, W] bool)`` for every pixel.

    ``xy`` is the ground point (metres) under pixel ``(row i, col j)``, image
    point ``(u, v) = (j, i)``; ``jac[..., a, b]`` is ``d xy_a / d (u, v)_b``;
    ``ground`` is True where the pixel's ray meets Z = 0 in front of the camera.
    Computed in float64.
    """
    H = ground_homography(K, R, t)
    if abs(np.linalg.det(H)) < 1e-12:
        raise ValueError("the camera centre lies on the ground plane: no ground homography")
    Hi = torch.as_tensor(np.linalg.inv(H), dtype=torch.float64, device=device)
    v, u = torch.meshgrid(torch.arange(height, dtype=torch.float64, device=device),
                          torch.arange(width, dtype=torch.float64, device=device), indexing="ij")
    p0 = Hi[0, 0] * u + Hi[0, 1] * v + Hi[0, 2]
    p1 = Hi[1, 0] * u + Hi[1, 1] * v + Hi[1, 2]
    p2 = Hi[2, 0] * u + Hi[2, 1] * v + Hi[2, 2]
    ground = p2 > _MIN_INV_DEPTH
    p2s = torch.where(ground, p2, torch.ones_like(p2))
    x, y = p0 / p2s, p1 / p2s
    # d(p_a / p_2)/du = (Hi[a, 0] - (p_a / p_2) Hi[2, 0]) / p_2, likewise for v.
    jac = torch.stack([
        torch.stack([(Hi[0, 0] - x * Hi[2, 0]) / p2s, (Hi[0, 1] - x * Hi[2, 1]) / p2s], -1),
        torch.stack([(Hi[1, 0] - y * Hi[2, 0]) / p2s, (Hi[1, 1] - y * Hi[2, 1]) / p2s], -1),
    ], -2)
    return torch.stack([x, y], -1), jac, ground


def _sample_level(level: torch.Tensor, col: torch.Tensor, row: torch.Tensor, scale: float):
    """Bilinear read of ``level`` at level-0 texel coordinates ``(col, row)``
    (edge-based: texel ``k`` spans ``[k, k + 1)``), ``scale = 2^L``."""
    h, w = level.shape[2], level.shape[3]
    gx = 2.0 * col / (w * scale) - 1.0
    gy = 2.0 * row / (h * scale) - 1.0
    grid = torch.stack([gx, gy], -1).to(level.dtype)[None, None]       # [1, 1, N, 2]
    out = F.grid_sample(level, grid, mode="bilinear", padding_mode="border", align_corners=False)
    return out[0, :, 0, :].T                                           # [N, 3]


def sample_field(pyr: FieldPyramid, K, R, t, width: int, height: int, *, max_aniso: int = 4):
    """``(rgb [H, W, 3] float32, mask [H, W] bool)``: the field's colour where the
    pixel sees the textured ground, zeros and False elsewhere."""
    if max_aniso < 1:
        raise ValueError(f"max_aniso must be >= 1, got {max_aniso}")
    dev = pyr.device
    xy, jac, ground = pixel_ground(K, R, t, width, height, device=dev)
    col = (xy[..., 0] - pyr.x_min) / pyr.res_m                         # _to_px, level-0 texels
    row = (pyr.y_max - xy[..., 1]) / pyr.res_m
    inside = ground & (col >= 0) & (col <= pyr.width) & (row >= 0) & (row <= pyr.height)
    rgb = torch.zeros(height, width, 3, dtype=torch.float32, device=dev)
    if not bool(inside.any()):
        return rgb, inside

    sel = inside.reshape(-1)
    c, r = col.reshape(-1)[sel], row.reshape(-1)[sel]
    # pixel -> texel Jacobian: the row axis runs against y.
    J = jac.reshape(-1, 2, 2)[sel] / pyr.res_m
    J = torch.stack([J[:, 0], -J[:, 1]], 1)
    # 2x2 SVD in closed form: the eigenvalues of J J^T are the squared singular values and its
    # leading eigenvector is the footprint's long axis on the texture.
    p = J[:, 0, 0] ** 2 + J[:, 0, 1] ** 2
    q = J[:, 0, 0] * J[:, 1, 0] + J[:, 0, 1] * J[:, 1, 1]
    s = J[:, 1, 0] ** 2 + J[:, 1, 1] ** 2
    mid, rad = 0.5 * (p + s), torch.sqrt((0.5 * (p - s)) ** 2 + q ** 2)
    s_max = torch.sqrt(mid + rad)
    s_min = torch.sqrt((mid - rad).clamp_min(0.0))
    theta = 0.5 * torch.atan2(2.0 * q, p - s)
    major_c, major_r = s_max * torch.cos(theta), s_max * torch.sin(theta)
    n_taps = torch.clamp(torch.ceil(s_max / s_min.clamp_min(1e-12) - 1e-6), 1, max_aniso)
    foot = torch.maximum(s_max / n_taps, s_min)
    n_lv = len(pyr.levels)
    lod = torch.log2(foot.clamp_min(1e-12)).clamp(0.0, n_lv - 1)
    lo = torch.floor(lod).long()
    frac = (lod - lo).to(torch.float32)
    hi = (lo + 1).clamp(max=n_lv - 1)

    acc = torch.zeros(c.shape[0], 3, dtype=torch.float32, device=dev)
    for k in range(max_aniso):
        # tap k of n at ((k + 0.5) / n - 0.5) of the long axis, so the n taps tile the footprint
        use = k < n_taps
        if not bool(use.any()):
            break
        off = (k + 0.5) / n_taps - 0.5
        tc, tr = c + off * major_c, r + off * major_r
        for lv in range(n_lv):
            wgt = (torch.where(lo == lv, 1.0 - frac, torch.zeros_like(frac))
                   + torch.where((hi == lv) & (lo != lv), frac, torch.zeros_like(frac)))
            m = (wgt > 0) & use
            if not bool(m.any()):
                continue
            idx = torch.nonzero(m, as_tuple=True)[0]
            acc.index_add_(0, idx, wgt[idx, None] * _sample_level(pyr.levels[lv], tc[idx], tr[idx], 2.0 ** lv))
    acc = acc / n_taps[:, None].to(torch.float32)
    rgb.reshape(-1, 3)[sel] = acc
    return rgb, inside


def draw_field(tex_rgb_pyramid: FieldPyramid, res_m, extent, K, R, t, W: int, H: int,
               background, device="cpu", *, max_aniso: int = 4):
    """``(image [H, W, 3] float32, ground mask [H, W] bool)``: the field over the
    background, a colour triple or an ``[H, W, 3]`` image as ``splat_torch.render``
    takes it. ``res_m`` and ``extent`` must be the ones the pyramid was built with
    (checked, so a texture from another grid fails here rather than drawing shifted).
    """
    pyr = tex_rgb_pyramid
    x_min, _x_max, _y_min, y_max = (float(v) for v in extent)
    if (abs(float(res_m) - pyr.res_m) > 1e-9 or abs(x_min - pyr.x_min) > 1e-9
            or abs(y_max - pyr.y_max) > 1e-9):
        raise ValueError(f"draw_field: res_m/extent ({res_m}, {extent}) differ from the pyramid's "
                         f"({pyr.res_m}, x_min {pyr.x_min}, y_max {pyr.y_max})")
    if pyr.device != torch.device(device):
        raise ValueError(f"draw_field: pyramid on {pyr.device}, asked to draw on {device}")
    rgb, mask = sample_field(pyr, K, R, t, W, H, max_aniso=max_aniso)
    dev = rgb.device
    if torch.is_tensor(background):
        bg = background.to(dev, torch.float32)
    else:
        bg = torch.as_tensor(np.asarray(background, np.float32), device=dev)
    if bg.ndim == 1:
        if bg.shape[0] != 3:
            raise ValueError(f"background colour must be 3 values, got {tuple(bg.shape)}")
        bg = bg[None, None, :].expand(H, W, 3)
    elif tuple(bg.shape) != (H, W, 3):
        raise ValueError(f"background image must be [{H}, {W}, 3], got {tuple(bg.shape)}")
    return torch.where(mask[..., None], rgb, bg), mask
