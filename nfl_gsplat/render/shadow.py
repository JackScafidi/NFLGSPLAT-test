"""Ground shadows and foot contact for the hi-fi render (review V02, fix chunk F01).

WHY. Nothing in the video render touches the ground: every body is lit by its own normals
(render.shade) and composited over an evenly lit field, so a correctly placed player still reads as
pasted on. A cast shadow from the key light and a soft contact darkening under each planted foot are
the cheapest cues that a body stands on the turf (the browser viewer already casts shadows from the
same key light, viewer/play_room.html).

HOW. The shadow lives on the ground plane, so it is built there and moved into the image with the
plane's homography, exactly:

1. Every caster triangle (each body's posed mesh, the ball) is projected onto z = 0 along the key light
   (``project_to_ground``) and rasterised as a UNION into a top-down grid over the bodies
   (``rasterize_triangles``). A union matters: splatting each body splat as a dark disc, the first idea in
   F01, compounds the opacity wherever the front and back of a body project to the same spot (1 - 0.65^k),
   so the shadow's darkness would follow the mesh's depth complexity instead of being one even shade.
2. The mask is blurred by ``softness_m`` (a stadium has many lights; the key shadow is soft) and turned
   into a darkening factor ``1 - opacity * mask``.
3. Contact: a Gaussian blob under each ankle, strongest when the ankle is at its standing height and
   gone by ``contact_fade_m`` above it, multiplies in ``1 - contact * blob``.
4. ``shade_image`` warps the factor grid into the camera with ``H = K [r1 r2 t]`` (the ground plane's
   homography), sets it to 1 where a pixel's ray never meets the ground in front of the camera, and
   multiplies the FIELD layer by it. 05k renders the field and the bodies in two passes when shadows are
   on, so shadows darken the turf and never the players (bodies stand above z = 0, so they are always in
   front of the field and the two-pass composite equals the one-pass one).

Off unless 05k is run with ``--shadows``.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from nfl_gsplat.render.shade import KEY_LIGHT
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

RES_M: float = 0.03               # metres per cell of the top-down shadow grid
OPACITY: float = 0.38             # how much of the turf's light the key shadow removes
SOFTNESS_M: float = 0.05          # sigma of the shadow's penumbra
CONTACT: float = 0.45             # darkening under a planted foot
CONTACT_SIGMA_M: float = 0.10     # the contact blob's sigma
CONTACT_FADE_M: float = 0.15      # the blob is gone when the ankle is this far above its standing height
ANKLE_REST_Z_M: float = 0.08      # a standing ankle's height above the turf (play_timeline.ANKLE_Z_M)
MARGIN_M: float = 0.6
MAX_CELLS: int = 6_000_000        # the grid coarsens past this rather than use gigabytes on a spread-out frame
MIN_LIGHT_Z: float = 0.15         # a light closer to the horizon than this casts unbounded shadows: refused


@dataclass(frozen=True)
class GroundShadow:
    """A darkening factor on the ground: ``factor[r, c]`` covers the cell centred at
    ``(x0 + (c + 0.5) res, y1 - (r + 0.5) res)`` (row 0 is +y, as the field texture)."""
    factor: np.ndarray
    x0: float
    y1: float
    res_m: float

    def cell_to_ground(self) -> np.ndarray:
        """3x3 affine from (col, row, 1) to ground (x, y, 1)."""
        r = self.res_m
        return np.array([[r, 0.0, self.x0 + 0.5 * r], [0.0, -r, self.y1 - 0.5 * r], [0.0, 0.0, 1.0]])


def _unit_light(light) -> np.ndarray:
    L = np.asarray(KEY_LIGHT if light is None else light, float)
    L = L / np.linalg.norm(L)
    if L[2] < MIN_LIGHT_Z:
        raise ValueError(f"light {tuple(L)} is too low (z {L[2]:.2f} < {MIN_LIGHT_Z}): shadows would run to infinity")
    return L


def project_to_ground(points, light=None) -> np.ndarray:
    """``[N, 2]`` ground (z = 0) points where the key light's rays through ``points [N, 3]`` land.
    ``light`` points TOWARD the light (render.shade.KEY_LIGHT's convention)."""
    L = _unit_light(light)
    P = np.asarray(points, float).reshape(-1, 3)
    return P[:, :2] - (P[:, 2:3] / L[2]) * L[None, :2]


def rasterize_triangles(tri, shape) -> np.ndarray:
    """Boolean ``shape`` mask, True at every cell whose centre lies in ANY of the triangles ``tri [F, 3, 2]``
    given in cell units (col, row; cell (c, r) has its centre at (c + 0.5, r + 0.5)). A union, unlike
    cv2.fillPoly, which fills overlapping polygons even-odd and leaves holes where they overlap."""
    h, w = int(shape[0]), int(shape[1])
    mask = np.zeros(h * w, bool)
    tri = np.asarray(tri, float).reshape(-1, 3, 2)
    if not len(tri):
        return mask.reshape(h, w)
    lo = np.floor(tri.min(axis=1) - 0.5).astype(np.int64)            # first cell whose centre may be inside
    hi = np.ceil(tri.max(axis=1) - 0.5).astype(np.int64)
    span = np.maximum(hi - lo + 1, 1).max(axis=1)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    keep = np.abs(area) > 1e-12
    # triangles grouped by their window size, so a few long slivers do not set the window for all
    for size in (2, 4, 8, 16, 32, 64, 128):
        sel = np.flatnonzero(keep & (span <= size) & (span > size // 2 if size > 2 else span <= 2))
        if not len(sel):
            continue
        for s0 in range(0, len(sel), max(1, 2_000_000 // (size * size))):
            idx = sel[s0:s0 + max(1, 2_000_000 // (size * size))]
            off = np.arange(size)
            cx = lo[idx, 0][:, None, None] + off[None, None, :]             # [n, 1, size]
            cy = lo[idx, 1][:, None, None] + off[None, :, None]             # [n, size, 1]
            px, py = cx + 0.5, cy + 0.5
            sgn = np.sign(area[idx])[:, None, None]

            def edge(p, q, px=px, py=py, idx=idx, sgn=sgn):
                return sgn * ((q[idx, 0] - p[idx, 0])[:, None, None] * (py - p[idx, 1][:, None, None])
                              - (q[idx, 1] - p[idx, 1])[:, None, None] * (px - p[idx, 0][:, None, None]))

            inside = (edge(a, b) >= 0) & (edge(b, c) >= 0) & (edge(c, a) >= 0)
            inside &= (cx >= 0) & (cx < w) & (cy >= 0) & (cy < h)
            cxb = np.broadcast_to(cx, inside.shape)
            cyb = np.broadcast_to(cy, inside.shape)
            mask[(cyb[inside] * w + cxb[inside])] = True
    big = np.flatnonzero(keep & (span > 128))
    if len(big):                                                        # rare: a degenerate grazing sliver
        import cv2

        canvas = mask.reshape(h, w).view(np.uint8)
        for i in big:
            cv2.fillConvexPoly(canvas, np.round(tri[i] - 0.5).astype(np.int32), 1)
        mask = canvas.view(bool).reshape(-1)
    return mask.reshape(h, w)


def _blur(img, sigma_cells: float) -> np.ndarray:
    if sigma_cells <= 0:
        return img
    import cv2

    return cv2.GaussianBlur(img, (0, 0), sigma_cells, borderType=cv2.BORDER_CONSTANT)


def shadow_map(casters, ankles=(), *, light=None, res_m: float = RES_M, opacity: float = OPACITY,
               softness_m: float = SOFTNESS_M, contact: float = CONTACT, contact_sigma_m: float = CONTACT_SIGMA_M,
               contact_fade_m: float = CONTACT_FADE_M, ankle_rest_z_m: float = ANKLE_REST_Z_M,
               margin_m: float = MARGIN_M) -> GroundShadow | None:
    """The frame's darkening factor on the ground, or None with nothing to cast.

    ``casters``: ``(vertices [V, 3], faces [F, 3])`` per body (and the ball), world metres, z up.
    ``ankles``: world ankle positions ``[k, 3]`` (any number per body) for the contact blobs."""
    L = _unit_light(light)
    tris, pts = [], []
    for verts, faces in casters:
        v = np.asarray(verts, float)
        if not len(v):
            continue
        v = np.column_stack([v[:, :2], np.maximum(v[:, 2], 0.0)])        # a vertex under the turf casts from it
        g = project_to_ground(v, L)
        tris.append(g[np.asarray(faces, np.int64)])
        pts.append(g)
    ank = np.asarray(ankles, float).reshape(-1, 3)
    if ank.size:
        pts.append(ank[:, :2])
    if not pts:
        return None
    allp = np.concatenate(pts)
    x0, y0 = allp.min(axis=0) - margin_m
    x1, y1 = allp.max(axis=0) + margin_m
    res = float(res_m)
    while (x1 - x0) * (y1 - y0) / (res * res) > MAX_CELLS:
        res *= 1.5
    w = int(np.ceil((x1 - x0) / res))
    h = int(np.ceil((y1 - y0) / res))
    factor = np.ones((h, w), np.float32)
    if tris and opacity > 0:
        t = np.concatenate(tris)
        cells = np.stack([(t[..., 0] - x0) / res, (y1 - t[..., 1]) / res], axis=-1)
        mask = rasterize_triangles(cells, (h, w)).astype(np.float32)
        factor *= 1.0 - float(opacity) * np.clip(_blur(mask, softness_m / res), 0.0, 1.0)
    if ank.size and contact > 0:
        strength = np.clip(1.0 - (ank[:, 2] - ankle_rest_z_m) / max(contact_fade_m, 1e-6), 0.0, 1.0)
        blob = np.zeros((h, w), np.float32)
        c = np.floor((ank[:, 0] - x0) / res).astype(int)
        r = np.floor((y1 - ank[:, 1]) / res).astype(int)
        ok = (strength > 0) & (c >= 0) & (c < w) & (r >= 0) & (r < h)
        np.add.at(blob, (r[ok], c[ok]), strength[ok])
        sig = contact_sigma_m / res
        blob = _blur(blob, sig) * (2.0 * np.pi * sig * sig)              # a lone planted ankle peaks at 1
        factor *= 1.0 - float(contact) * np.clip(blob, 0.0, 1.0)
    return GroundShadow(factor=factor, x0=float(x0), y1=float(y1), res_m=res)


def ground_homography(K, R, t) -> np.ndarray:
    """3x3 ``H`` with ``pixel ~ H [x, y, 1]`` for ground points (z = 0); ``x_cam = R x_world + t``."""
    R = np.asarray(R, float)
    return np.asarray(K, float) @ np.column_stack([R[:, 0], R[:, 1], np.asarray(t, float).reshape(3)])


def ground_visible(K, R, width: int, height: int) -> np.ndarray:
    """``[height, width]`` bool: pixels (integer centres, as the splatter samples them) whose ray points
    down to the ground in front of a camera above it. A homography also maps the plane BEHIND the camera
    into the image, above the horizon; this mask keeps that out of the sky."""
    A = np.asarray(R, float).T @ np.linalg.inv(np.asarray(K, float))
    u = np.arange(width, dtype=float)[None, :]
    v = np.arange(height, dtype=float)[:, None]
    return (A[2, 0] * u + A[2, 1] * v + A[2, 2]) < 0


def factor_image(gs: GroundShadow, K, R, t, width: int, height: int) -> np.ndarray:
    """``[height, width]`` float32 darkening factor of ``gs`` seen by the camera (1 where it does not reach)."""
    import cv2

    M = ground_homography(K, R, t) @ gs.cell_to_ground()               # cell -> pixel
    out = cv2.warpPerspective(gs.factor, M, (int(width), int(height)), flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=1.0)
    out[~ground_visible(K, R, width, height)] = 1.0
    return out


def shade_image(img, gs: GroundShadow | None, K, R, t):
    """``img`` (``[H, W, 3]`` numpy or torch) times the shadow factor; unchanged when ``gs`` is None."""
    if gs is None:
        return img
    h, w = img.shape[:2]
    f = factor_image(gs, K, R, t, w, h)
    try:
        import torch

        if torch.is_tensor(img):
            return img * torch.from_numpy(f).to(img.device, img.dtype)[:, :, None]
    except ImportError:                                                 # numpy-only environments
        pass
    return np.asarray(img) * f[:, :, None]
