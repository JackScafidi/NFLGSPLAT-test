"""The field drawn as a filtered texture on the ground plane, for the hi-fi render's background.

WHY. 05k draws the field as one flat Gaussian per texel (procedural_field.texture_to_gaussians: sigma
half a texel, opacity 0.99). Up close a texel spans many pixels and the discs leave the background
showing between their centres (a dark lattice: at the centre of a texel cell four discs of sigma 0.5
texel each reach only alpha 0.36, so about 15% of the backdrop shows through). Far away many texels fall
in one pixel and the front-to-back composite keeps whichever disc is nearest the camera, a point sample
with no prefilter, so the yard lines and mowing stripes alias. And a 0.12 m texel cannot draw a 4-inch
line or a 0.10 m hash mark sharply. The field is a plane, so the right primitive is a texture seen
through the ground homography, filtered as a texture is.

WHAT. :class:`GroundTexture` is built once from a BGR uint8 texture in procedural_field's texel
convention (footage_texture.texel_to_ground: texel ``(col, row)`` is centred at
``(x_min + (col + 0.5) res, y_max - (row + 0.5) res)``). It holds a mip pyramid (Williams 1983,
"Pyramidal Parametrics"): each level is the 2x2 box average of the one below, the exact area average,
so the turf's mean colour is the same at every distance and level ``L``'s texel ``j`` covers exactly
level-0 texels ``[j 2^L, (j + 1) 2^L)``. A Gaussian pyramid (cv2.pyrDown) would cut a little more
aliasing per level but puts each level half a texel off that grid and blurs more; the anisotropic taps
below already do the work a wider kernel would. Filtering is in linear light by default (sRGB decoded at
build, encoded at the output): a camera integrates light, so a white line on turf seen from afar is the
linear average, which the sRGB-space average draws too dark.

:meth:`GroundTexture.render` maps every output pixel (centres at integer coordinates, OpenCV's and
cameras.npz's convention, the same as compositing.appearance.project) through the inverse of the
texel-to-image homography ``K [r1 r2 t] T`` to texel coordinates, takes the analytic Jacobian of that map
per pixel and filters the pixel's footprint: the footprint ellipse's axes are the singular values of the
Jacobian (EWA's ellipse, Heckbert 1989), ``N = min(ceil(major / minor), max_aniso)`` bilinear taps are
spread along the major axis over one pixel, each at the level ``log2(major / N)``, trilinear between the
two nearest levels -- the EXT_texture_filter_anisotropic rule with the true ellipse axes in place of
the screen-axis derivatives (which under-count the anisotropy of a footprint diagonal to the screen).
Coverage is the exact area of the pixel inside the projected texture extent and below the horizon,
each of the five boundary lines (four extent edges, the horizon) being a straight line in the image,
so the field's edge is anti-aliased like any other edge.

All work is per frame on the CPU: numpy and one cv2.remap into a single mip atlas per band of rows,
the bands on a thread pool. A 1920x1080 frame of a 0.03 m procedural field took 0.16-0.23 s on 4 cores
(05k's default camera, a sideline camera, a grazing 2 m camera, a 3 m close-up). Results are cached by
camera pose, so a still camera renders once.
"""
from __future__ import annotations

import collections

import numpy as np

from nfl_gsplat.errors import SetupError
from nfl_gsplat.field.footage_texture import ground_homography, texel_to_ground, texture_shape
from nfl_gsplat.field.procedural_field import texture_extent

MAX_ANISO: int = 16            # taps along the footprint's major axis, the common GPU maximum
CACHE_SIZE: int = 4            # poses kept by render(); a still camera needs one
_REMAP_COLS: int = 1024        # samples per row of the remap map (cv2 limits each side to < 32767)
_ATLAS_MAX: int = 32767        # cv2.remap's source-size limit
_GUTTER: int = 2               # texels between levels in the atlas
_BANDS: int = 16               # row bands rendered in parallel
_ENCODE_N: int = 65535         # linear -> sRGB lookup entries (error < 2e-4 near black, far below 1/255)


def srgb_to_linear(c):
    """The sRGB EOTF (IEC 61966-2-1) on values in [0, 1]."""
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    """The inverse of :func:`srgb_to_linear`."""
    c = np.clip(np.asarray(c, np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


_ENCODE_LUT = linear_to_srgb(np.arange(_ENCODE_N + 1) / _ENCODE_N).astype(np.float32)


def _halve(a: np.ndarray) -> np.ndarray:
    """2x2 box average; an odd side is padded by repeating its last row or column."""
    h, w = a.shape[:2]
    if h % 2 or w % 2:
        a = np.pad(a, ((0, h % 2), (0, w % 2), (0, 0)), mode="edge")
    return 0.25 * (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2])


class GroundTexture:
    """A field texture on the ground plane ``z = 0``, mip-mapped, rendered per camera with
    anisotropic trilinear filtering and an anti-aliased coverage mask.

    ``texture`` is BGR uint8 ``[H, W, 3]`` (procedural_field.render_field_texture or a 05l
    field_texture.npz), ``res_m`` metres per texel, ``extent`` ``(x_min, x_max, y_min, y_max)``
    (default procedural_field.texture_extent()); the shape must be the one those give. ``output_linear``
    returns the filtered light as it is, linear, for a render that composites in linear light (05k
    ``--linear``); default False encodes it to sRGB.
    """

    def __init__(self, texture: np.ndarray, res_m: float, extent=None, *, linear: bool = True,
                 max_aniso: int = MAX_ANISO, lod_bias: float = 0.0, output_linear: bool = False):
        tex = np.asarray(texture)
        if tex.ndim != 3 or tex.shape[2] != 3 or tex.dtype != np.uint8:
            raise SetupError(f"GroundTexture wants a BGR uint8 [H, W, 3] texture, got {tex.dtype} {tex.shape}")
        if not res_m > 0:
            raise SetupError(f"res_m must be positive, got {res_m}")
        self.extent = tuple(float(v) for v in (texture_extent() if extent is None else extent))
        self.res_m = float(res_m)
        want = texture_shape(self.res_m, self.extent)
        if tex.shape[:2] != want:
            raise SetupError(f"texture is {tex.shape[1]}x{tex.shape[0]} texels but res_m={res_m} over extent "
                             f"{self.extent} gives {want[1]}x{want[0]}: pass the res_m and extent it was made at")
        self.linear = bool(linear)
        self.max_aniso = max(1, int(max_aniso))
        self.lod_bias = float(lod_bias)
        self.output_linear = bool(output_linear)

        rgb = tex[..., ::-1]
        if self.linear:
            lut = srgb_to_linear(np.arange(256) / 255.0).astype(np.float32)
            level = lut[rgb]
        else:
            level = rgb.astype(np.float32) / np.float32(255.0)
        levels = [np.ascontiguousarray(level, np.float32)]
        while max(levels[-1].shape[:2]) > 1:
            levels.append(_halve(levels[-1]).astype(np.float32))
        self.n_levels = len(levels)
        self.level_shape = [lv.shape[:2] for lv in levels]

        # One atlas, so each frame is a single cv2.remap: level 0 on the left, the rest stacked in a
        # column to its right, each with a gutter (samples are clamped inside their own level).
        h0, w0 = levels[0].shape[:2]
        col_x = w0 + _GUTTER
        offs = [(0, 0)]
        y = 0
        for lv in levels[1:]:
            offs.append((col_x, y))
            y += lv.shape[0] + _GUTTER
        aw = col_x + (levels[1].shape[1] if len(levels) > 1 else 0)
        ah = max(h0, y)
        if aw >= _ATLAS_MAX or ah >= _ATLAS_MAX:
            raise SetupError(f"the mip atlas would be {aw}x{ah} texels, past cv2.remap's {_ATLAS_MAX} limit; "
                             f"use a coarser res_m than {res_m}")
        atlas = np.zeros((ah, aw, 3), np.float32)
        for (ox, oy), lv in zip(offs, levels):
            atlas[oy:oy + lv.shape[0], ox:ox + lv.shape[1]] = lv
        self.atlas = atlas
        self._off_x = np.array([o[0] for o in offs], np.float64)
        self._off_y = np.array([o[1] for o in offs], np.float64)
        self._max_x = np.array([s[1] - 1 for s in self.level_shape], np.float64)
        self._max_y = np.array([s[0] - 1 for s in self.level_shape], np.float64)
        self._scale = 0.5 ** np.arange(self.n_levels, dtype=np.float64)
        self._off_x32, self._off_y32 = self._off_x.astype(np.float32), self._off_y.astype(np.float32)
        self._max_x32, self._max_y32 = self._max_x.astype(np.float32), self._max_y.astype(np.float32)
        self._scale32 = self._scale.astype(np.float32)
        # texel (col, row) -> ground (x, y); the texture's own edges in continuous texel coordinates
        self.T = texel_to_ground(self.res_m, self.extent)
        self._cache: collections.OrderedDict = collections.OrderedDict()

    # ------------------------------------------------------------------ geometry
    def image_to_texel(self, K, R, t) -> np.ndarray:
        """``[3, 3]`` mapping image ``(x, y, 1)`` to texel ``(a, b, w)``; ``(a / w, b / w)`` is the
        level-0 texel coordinate and ``w`` is ``1 / depth`` of the ground point (positive in front)."""
        return np.linalg.inv(ground_homography(K, R, t) @ self.T)

    def coverage(self, M: np.ndarray, width: int, height: int, rows=None) -> np.ndarray:
        """``[H, W]`` float32 (or the image rows ``rows = (y0, y1)``): the area of each pixel inside the
        projected texture and in front of the camera, each boundary taken as a straight image line (box
        pixel filter, one line at a time)."""
        h_tex, w_tex = self.level_shape[0]
        y0, y1 = (0, height) if rows is None else rows
        height = y1 - y0
        xs = np.arange(width, dtype=np.float64)
        ys = np.arange(y0, y1, dtype=np.float64)
        a, b, w = M[0], M[1], M[2]
        # inside when the expression is positive (with w > 0): s >= -0.5, s <= W - 0.5, same for t, w > 0
        lines = (a + 0.5 * w, (w_tex - 0.5) * w - a, b + 0.5 * w, (h_tex - 0.5) * w - b, w)
        cov = None
        for ln in lines:
            norm = np.hypot(ln[0], ln[1])
            if norm < 1e-300:                    # the line is at infinity: all on one side
                if ln[2] <= 0:
                    return np.zeros((height, width), np.float32)
                continue
            row = (ln[1] * ys + ln[2]) / norm + 0.5
            col = ln[0] * xs / norm
            if row.max() + col.max() <= 0.0:     # the whole frame is outside this line
                return np.zeros((height, width), np.float32)
            if row.min() + col.min() >= 1.0:     # the whole frame is inside it
                continue
            d = row.astype(np.float32)[:, None] + col.astype(np.float32)[None, :]
            np.clip(d, 0.0, 1.0, out=d)
            if cov is None:
                cov = d
            else:
                cov *= d
        return np.ones((height, width), np.float32) if cov is None else cov

    # ------------------------------------------------------------------ render
    def render(self, K, R, t, width: int, height: int):
        """``(rgb [H, W, 3] float32 sRGB-encoded RGB in [0, 1], coverage [H, W] float32)`` of the ground
        texture seen by camera ``x = K (R X + t)``. ``rgb`` is the texture's colour (not premultiplied)
        where coverage > 0 and 0 elsewhere. Cached by pose; the arrays are read-only."""
        K = np.ascontiguousarray(K, np.float64)
        R = np.ascontiguousarray(R, np.float64)
        t = np.ascontiguousarray(np.asarray(t, np.float64).reshape(3))
        key = (K.tobytes(), R.tobytes(), t.tobytes(), int(width), int(height))
        hit = self._cache.get(key)
        if hit is not None:
            self._cache.move_to_end(key)
            return hit
        out = self._render(K, R, t, int(width), int(height))
        for arr in out:
            arr.setflags(write=False)
        self._cache[key] = out
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        return out

    def over(self, background, K, R, t, width: int, height: int) -> np.ndarray:
        """``[H, W, 3]`` float32: the ground composited over ``background`` (an RGB triple or an
        ``[H, W, 3]`` array or tensor) by coverage."""
        rgb, cov = self.render(K, R, t, width, height)
        if hasattr(background, "detach"):
            background = background.detach().cpu().numpy()
        bg = np.broadcast_to(np.asarray(background, np.float32), (height, width, 3))
        c = cov[..., None]
        return (rgb * c + bg * (1.0 - c)).astype(np.float32)

    def _render(self, K, R, t, width, height):
        M = self.image_to_texel(K, R, t)
        rgb = np.zeros((height, width, 3), np.float32)
        cov = np.zeros((height, width), np.float32)
        # bands of rows on a thread pool: numpy's ufuncs and cv2.remap release the GIL, and the per-pixel
        # work is independent
        n_bands = max(1, min(_BANDS, height))
        edges = np.linspace(0, height, n_bands + 1).round().astype(int)
        jobs = [(int(a), int(b)) for a, b in zip(edges[:-1], edges[1:]) if b > a]
        if len(jobs) == 1:
            self._render_band(M, width, height, *jobs[0], rgb, cov)
        else:
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=min(len(jobs), _threads())) as ex:
                for fut in [ex.submit(self._render_band, M, width, height, a, b, rgb, cov) for a, b in jobs]:
                    fut.result()
        return rgb, cov

    def _render_band(self, M, width, height, y_lo, y_hi, rgb_out, cov_out):
        """Rows ``y_lo:y_hi`` of :meth:`_render`, written into ``rgb_out`` and ``cov_out``."""
        cov = self.coverage(M, width, height, rows=(y_lo, y_hi))
        cov_out[y_lo:y_hi] = cov
        rgb = rgb_out[y_lo:y_hi]
        idx = np.flatnonzero(cov.ravel() > 0)
        if idx.size == 0:
            return
        f32 = np.float32
        # texel coordinates in float64 (the projective divide near the far edge), the rest in float32,
        # which is 4x faster here and ample for a filter footprint
        y = (idx // width + y_lo).astype(np.float64)
        x = (idx % width).astype(np.float64)
        w = M[2, 0] * x + M[2, 1] * y + M[2, 2]
        np.maximum(w, 1e-12, out=w)              # the half-pixel band at the horizon: far, clamped below
        s = ((M[0, 0] * x + M[0, 1] * y + M[0, 2]) / w).astype(f32)
        tt = ((M[1, 0] * x + M[1, 1] * y + M[1, 2]) / w).astype(f32)
        inv_w = (1.0 / w).astype(f32)
        del x, y, w
        m = M.astype(f32)
        # Jacobian of (s, t) with respect to (x, y), level-0 texels per pixel
        sx, sy = (m[0, 0] - s * m[2, 0]) * inv_w, (m[0, 1] - s * m[2, 1]) * inv_w
        tx, ty = (m[1, 0] - tt * m[2, 0]) * inv_w, (m[1, 1] - tt * m[2, 1]) * inv_w
        # the footprint ellipse J (unit disc): axes = singular values, major direction = top
        # eigenvector of J J^T
        e, f, g = sx * sx + sy * sy, sx * tx + sy * ty, tx * tx + ty * ty
        del sx, sy, tx, ty
        half = f32(0.5) * (e + g)
        root = np.sqrt(f32(0.25) * (e - g) ** 2 + f * f)
        lam1 = half + root
        major = np.sqrt(lam1)
        minor = np.sqrt(np.maximum(half - root, f32(1e-12) * lam1 + f32(1e-30)))
        big_e = e >= g
        vx = np.where(big_e, lam1 - g, f)
        vy = np.where(big_e, f, lam1 - e)
        vn = np.hypot(vx, vy)
        iso = vn <= f32(1e-6) * lam1             # a round footprint: any direction (and no extra taps)
        vn[iso] = 1.0
        vx /= vn
        vy /= vn
        vx[iso], vy[iso] = 1.0, 0.0
        del e, f, g, half, root, lam1, big_e, vn, iso
        n_taps = np.ceil(major / minor - f32(1e-4))
        np.clip(n_taps, 1, self.max_aniso, out=n_taps)
        lod = np.log2(np.maximum(np.maximum(major / n_taps, minor), f32(1e-12))) + f32(self.lod_bias)
        np.clip(lod, 0.0, self.n_levels - 1, out=lod)
        l0 = lod.astype(np.int8)                 # floor: lod >= 0
        frac = (lod - l0).astype(f32)
        n_taps = n_taps.astype(np.int32)         # int8 wrapped at 128 taps (max_aniso is a free parameter)
        del lod, minor

        # Pixels ordered by (two levels or one, tap count): the pixels that take tap i of a block are then a
        # contiguous tail of it, so every tap's samples and sums below are slices, not gathers.
        two = frac > 0
        order = np.argsort(two.astype(np.int64) * (self.max_aniso + 1) + n_taps, kind="stable")   # 64 collided past 63 taps
        n_taps, l0, frac, two = n_taps[order], l0[order], frac[order], two[order]
        s, tt = s[order], tt[order]
        step_x, step_y = (major * vx)[order], (major * vy)[order]   # one pixel along the major axis, texels
        del major, vx, vy
        inv_n = (1.0 / n_taps).astype(f32)
        n_one = int(np.count_nonzero(~two))
        blocks = [(0, n_one), (n_one, idx.size)]
        levels = [(l0, (1.0 - frac) * inv_n, 0, idx.size)]
        if n_one < idx.size:
            l1 = np.minimum(l0[n_one:] + 1, self.n_levels - 1)
            levels.append((l1, frac[n_one:] * inv_n[n_one:], n_one, idx.size))
        # per pixel and level: u = clamp(s * sc + (sc/2 - 1/2), 0, max) + offset (the level's texel grid)
        lev_tabs = []
        for lev, wl, a0, a1 in levels:
            sc = self._scale32[lev]
            lev_tabs.append((a0, a1, wl, sc, f32(0.5) * sc - f32(0.5), self._max_x32[lev], self._max_y32[lev],
                             self._off_x32[lev], self._off_y32[lev]))
        coords_x, coords_y, segments = [], [], []
        for i in range(int(n_taps.max())):
            for b0, b1 in blocks:
                if b1 <= b0:
                    continue
                c0 = b0 + int(np.searchsorted(n_taps[b0:b1], i, side="right"))   # first pixel with N > i
                if c0 >= b1:
                    continue
                si, ti = s[c0:b1], tt[c0:b1]
                if i or n_taps[b1 - 1] > 1:
                    n_i = n_taps[c0:b1]
                    o = (f32(i + 1.0) / (n_i + f32(1.0)) - f32(0.5)).astype(f32)
                    si = si + o * step_x[c0:b1]
                    ti = ti + o * step_y[c0:b1]
                for a0, a1, wl, sc, sh, mxx, mxy, ox, oy in lev_tabs:
                    if c0 < a0:                  # the second level exists only for the two-level block
                        continue
                    r = slice(c0 - a0, b1 - a0)
                    u = si * sc[r] + sh[r]
                    v = ti * sc[r] + sh[r]
                    np.maximum(u, 0.0, out=u)
                    np.minimum(u, mxx[r], out=u)
                    np.maximum(v, 0.0, out=v)
                    np.minimum(v, mxy[r], out=v)
                    u += ox[r]
                    v += oy[r]
                    coords_x.append(u)
                    coords_y.append(v)
                    segments.append((c0, b1, wl[r]))
        samples = _remap(self.atlas, np.concatenate(coords_x), np.concatenate(coords_y))
        acc = np.zeros((idx.size, 3), np.float32)
        p = 0
        for c0, c1, wl in segments:
            n = c1 - c0
            acc[c0:c1] += samples[p:p + n] * wl[:, None]
            p += n
        if self.linear and not self.output_linear:
            np.clip(acc, 0.0, 1.0, out=acc)
            acc = _ENCODE_LUT[(acc * f32(_ENCODE_N) + f32(0.5)).astype(np.int32)]
        rgb.reshape(-1, 3)[idx[order]] = np.clip(acc, 0.0, 1.0)


def _threads() -> int:
    import os

    try:
        return max(1, len(os.sched_getaffinity(0)))
    except AttributeError:                       # not on Linux
        return max(1, os.cpu_count() or 1)


def _remap(atlas: np.ndarray, mx: np.ndarray, my: np.ndarray) -> np.ndarray:
    """Bilinear samples ``[M, 3]`` of ``atlas`` at ``(mx, my)`` (pixel centres at integers)."""
    import cv2

    n = mx.size
    rows = -(-n // _REMAP_COLS)
    pad = rows * _REMAP_COLS - n
    if pad:
        mx = np.concatenate([mx, np.zeros(pad, np.float32)])
        my = np.concatenate([my, np.zeros(pad, np.float32)])
    out = np.empty((rows, _REMAP_COLS, 3), np.float32)
    # rows of the map in chunks below cv2's 32767 limit on the destination height
    for r0 in range(0, rows, 16384):
        r1 = min(rows, r0 + 16384)
        out[r0:r1] = cv2.remap(atlas, mx.reshape(rows, _REMAP_COLS)[r0:r1], my.reshape(rows, _REMAP_COLS)[r0:r1],
                               cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out.reshape(-1, 3)[:n]
