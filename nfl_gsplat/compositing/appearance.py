"""Colour a body from the footage that showed it.

WHY. The avatar twin's geometry is a prior (SMPL-X) because two fixed cameras
give no parallax to learn it from. Its appearance need not be: with the mesh
fixing where every surface point is, colour is a well-posed question from even
one view -- project the vertex into the frame the calibration says it is in,
read the pixel. Team colours, numbers and skin come from the real video
instead of a palette.

WHAT IS SAMPLED, AND WHAT IS NOT. A vertex takes the pixel under it only if it
faces the camera (normal against the viewing ray) and lands inside the frame;
the rest are left NaN for the caller to fill -- from another view, another
frame, or a fallback colour. Nothing here decides which frame is best; that is
the caller's job, and the median over several frames is the honest way to do
it, since a single frame carries motion blur and whoever ran in front.

The samples are bilinear at the projected point. At 140 px per player the
texture is coarse; that is what the footage has.

VISIBILITY (opt-in, ``visibility=True``; render review N1). The facing test
alone lets an arm across the chest, or another player running past, paint
onto the jersey: the torso vertex faces the camera and lands on the arm's
pixels. With visibility the body is z-buffered together with ``occluders``
(the other bodies placed on the same frame) by render.raster over its
projected box, and a vertex is kept only where the body itself is the
nearest surface at every pixel its bilinear sample reads. ``owner_mask`` adds the film's
side of the same question: the pixel must belong to THIS player in the
person masks (segment.person_masks; uncertain and other players' pixels
are dropped), eroded by one pixel because at 140 px the mask's boundary
pixels are half turf. The default (no visibility, no mask) is the old
sampling, bit for bit.
"""
from __future__ import annotations

import numpy as np

from nfl_gsplat.compositing.mesh_to_gaussians import vertex_normals

# A vertex must face the camera at least this much (cosine) to be sampled.
# 0.1 keeps grazing surfaces, which are what silhouettes are made of.
MIN_FACING: float = 0.1
# Pixels added round the body's projected box before z-buffering it: the rounded pixel of a vertex on
# the silhouette can sit one pixel outside the box of the projected vertices.
VIS_MARGIN_PX: int = 2
# Depth slack of the vertex-against-z-buffer test (render.raster.visible_vertices' tol_m): the depth
# difference across one pixel of a curved surface at broadcast scale.
VIS_TOL_M: float = 0.02


def project(vertices, K, R, t):
    """``(uv [V, 2], depth [V])`` of world points in a camera."""
    cam = np.asarray(vertices, np.float64) @ np.asarray(R, np.float64).T + np.asarray(t, np.float64)
    z = cam[:, 2]
    with np.errstate(invalid="ignore", divide="ignore"):
        u = K[0, 0] * cam[:, 0] / z + K[0, 2]
        v = K[1, 1] * cam[:, 1] / z + K[1, 2]
    return np.column_stack([u, v]), z


def sample_bilinear(image, uv):
    """Bilinear samples of ``image [H, W, C]`` at ``uv``; NaN outside."""
    image = np.asarray(image, np.float64)
    h, w = image.shape[:2]
    u, v = uv[:, 0], uv[:, 1]
    out = np.full((len(uv), image.shape[2]), np.nan)
    ok = np.isfinite(u) & np.isfinite(v) & (u >= 0) & (v >= 0) & (u <= w - 1) & (v <= h - 1)
    if not ok.any():
        return out
    u, v = u[ok], v[ok]
    x0 = np.floor(u).astype(int)
    y0 = np.floor(v).astype(int)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = (u - x0)[:, None]
    fy = (v - y0)[:, None]
    top = image[y0, x0] * (1 - fx) + image[y0, x1] * fx
    bot = image[y1, x0] * (1 - fx) + image[y1, x1] * fx
    out[ok] = top * (1 - fy) + bot * fy
    return out


def vertex_colours_from_view(vertices, faces, K, R, t, image_rgb, *,
                             min_facing: float = MIN_FACING, visibility: bool = False,
                             occluders=None, owner_mask=None, tol_m: float = VIS_TOL_M):
    """Per-vertex RGB in [0, 1] from one frame; NaN where unseen.

    ``image_rgb`` is ``[H, W, 3]`` uint8 or float in [0, 1], RGB order. The values are the image's
    own (display-encoded for footage); nothing here decodes them.

    ``visibility=True`` z-buffers the body with ``occluders`` (``[(vertices, faces), ...]`` of the
    other bodies on this frame, world metres) and keeps a vertex only if the body is the nearest
    surface at its pixel (see the module docstring). ``owner_mask`` is the film's ownership of the
    pixels by THIS player: a bool ``[H, W]`` array over the image, or a callable
    ``(x0, y0, w, h) -> bool [h, w]`` over an image window (e.g.
    ``lambda *win: frame_masks.labels(*win) == pid``); it is eroded by one pixel (3x3) and a vertex
    is kept only if its rounded pixel is in it. Both default off: the output is then exactly the
    facing-only sampling.
    """
    vertices = np.asarray(vertices, np.float64)
    K = np.asarray(K, np.float64)
    R = np.asarray(R, np.float64)
    t = np.asarray(t, np.float64).reshape(3)
    if occluders is not None and not visibility:
        raise ValueError("occluders are only used with visibility=True; pass visibility=True")
    normals = vertex_normals(vertices, faces)
    centre = -R.T @ t
    to_cam = centre[None, :] - vertices
    to_cam /= np.maximum(np.linalg.norm(to_cam, axis=1, keepdims=True), 1e-9)
    facing = (normals * to_cam).sum(1) >= min_facing
    uv, depth = project(vertices, K, R, t)
    img = np.asarray(image_rgb)
    if visibility or owner_mask is not None:
        facing = facing & _visible(vertices, faces, K, R, t, uv, depth, img.shape[:2],
                                   visibility=visibility, occluders=occluders,
                                   owner_mask=owner_mask, tol_m=tol_m)
    uv[~facing | (depth <= 0)] = np.nan
    if img.dtype == np.uint8:
        img = img.astype(np.float64) / 255.0
    return sample_bilinear(img, uv)


def turf_colour(image_rgb, *, step: int = 16):
    """Median colour of a subsampled frame: the field fills most of an All-22 frame."""
    return np.median(np.asarray(image_rgb, np.float32)[::step, ::step].reshape(-1, 3), axis=0)


def mask_turf(sample, turf, *, dist: float):
    """NaN out vertex samples within ``dist`` (RGB, 0..1) of the turf colour.

    At 140 px a limb is 3-5 px wide and most of its vertices sample pixels
    mixed with grass; a median over frames of those is khaki, not white or
    red (measured: 72-84 % of a body's vertices within 0.12 of turf, and the
    body rendered olive). A grass-coloured sample is not the body."""
    sample = np.array(sample, np.float32, copy=True)
    near = np.linalg.norm(sample - np.asarray(turf, np.float32)[None, :], axis=1) < dist
    sample[near] = np.nan
    return sample


def mesh_edges(faces) -> np.ndarray:
    """Unique undirected edges ``[E, 2]`` of a triangle mesh."""
    f = np.asarray(faces, np.int64)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0)
    e = np.sort(e, axis=1)
    return np.unique(e, axis=0)


def roughness(colours, faces) -> float:
    """Mean colour difference across mesh edges: speckle scores high, a
    jersey scores low. The measure for the smoothing below."""
    e = mesh_edges(faces)
    c = np.asarray(colours, np.float64)
    return float(np.abs(c[e[:, 0]] - c[e[:, 1]]).mean())


def smooth_colours(colours, faces, *, iters: int = 4, lam: float = 0.5) -> np.ndarray:
    """Laplacian smoothing of per-vertex colours over the mesh: each step
    moves a vertex ``lam`` of the way to the mean of its neighbours.

    WHY. At 140 px a vertex samples one to three valid pixels over the
    play and the per-vertex median is salt-and-pepper: red, white and
    green speckle across one jersey (the v3 fit, 2026-09-04). Four steps
    at 0.5 blend over a few centimetres, below the jersey-to-pants scale,
    and the speckle averages out. Not the fit's job: its smoothness term
    fights the data term on every noisy pixel."""
    c = np.array(colours, np.float64, copy=True)
    e = mesh_edges(faces)
    n = len(c)
    deg = np.bincount(e.ravel(), minlength=n).astype(np.float64)
    for _ in range(int(iters)):
        acc = np.zeros_like(c)
        np.add.at(acc, e[:, 0], c[e[:, 1]])
        np.add.at(acc, e[:, 1], c[e[:, 0]])
        mean = acc / np.maximum(deg, 1.0)[:, None]
        has = deg > 0
        c[has] = (1.0 - lam) * c[has] + lam * mean[has]
    return c


def median_colours(samples, *, fallback):
    """Median over ``[F, V, 3]`` frame samples, ignoring NaN; ``fallback`` where none."""
    samples = np.asarray(samples, np.float64)
    with np.errstate(all="ignore"):
        med = np.nanmedian(samples, axis=0)
    unseen = ~np.isfinite(med).all(1)
    out = med.copy()
    out[unseen] = np.asarray(fallback, np.float64).reshape(1, 3)
    return np.clip(out, 0.0, 1.0), unseen


def _visible(vertices, faces, K, R, t, uv, depth, shape, *, visibility, occluders, owner_mask,
             tol_m) -> np.ndarray:
    """``[V]`` bool: the vertices the z-buffer (``visibility``) and the film's ownership
    (``owner_mask``) both give to this body. A vertex outside the image is False."""
    from nfl_gsplat.render import raster

    H, W = int(shape[0]), int(shape[1])
    keep = np.zeros(len(vertices), bool)
    ok = np.isfinite(uv).all(1) & (depth > 0)
    if not ok.any():
        return keep
    lo = np.floor(uv[ok].min(0)) - VIS_MARGIN_PX
    hi = np.ceil(uv[ok].max(0)) + VIS_MARGIN_PX
    x0, y0 = int(max(lo[0], 0)), int(max(lo[1], 0))
    x1, y1 = int(min(hi[0], W - 1)), int(min(hi[1], H - 1))
    if x1 < x0 or y1 < y0:
        return keep
    w, h = x1 - x0 + 1, y1 - y0 + 1
    col = np.rint(uv[:, 0]) - x0
    row = np.rint(uv[:, 1]) - y0
    inside = ok & (col >= 0) & (col < w) & (row >= 0) & (row < h)
    keep[:] = inside
    k = np.flatnonzero(inside)
    rr, cc = row[k].astype(np.int64), col[k].astype(np.int64)
    if visibility:
        meshes = [(vertices, faces)] + [(np.asarray(v, np.float64), f) for v, f in (occluders or [])]
        frags = raster.rasterize(meshes, K, R, t, (x0, y0, w, h))
        vis = raster.visible_vertices(frags, 0, faces, len(vertices), vertices=vertices,
                                      K=K, R=R, t=t, tol_m=tol_m)
        # The face path of visible_vertices also passes a vertex whose neighbouring face shows one
        # pixel beside an occluder, and a bilinear sample reads four pixels: all four must be the
        # body's own, or an occluder's colour is mixed in at its edge.
        fx = np.floor(uv[k, 0]).astype(np.int64) - x0
        fy = np.floor(uv[k, 1]).astype(np.int64) - y0
        own_taps = np.ones(len(k), bool)
        for dy in (0, 1):
            for dx in (0, 1):
                ty, tx = fy + dy, fx + dx
                inb = (tx >= 0) & (tx < w) & (ty >= 0) & (ty < h)
                hit = np.zeros(len(k), bool)
                hit[inb] = frags.body[ty[inb], tx[inb]] == 0
                own_taps &= hit
        keep[k] &= vis[k] & own_taps
    if owner_mask is not None:
        own = _owner_window(owner_mask, x0, y0, w, h, H, W)
        keep[k] &= own[rr, cc]
    return keep


def _owner_window(owner_mask, x0, y0, w, h, H, W) -> np.ndarray:
    """The owner mask over the window ``(x0, y0, w, h)``, eroded by one pixel with a 3x3 minimum
    filter. It is read with a one-pixel margin so the erosion at the window's edge is the image's."""
    from scipy.ndimage import binary_erosion

    mx0, my0 = max(x0 - 1, 0), max(y0 - 1, 0)
    mx1, my1 = min(x0 + w + 1, W), min(y0 + h + 1, H)
    if callable(owner_mask):
        big = np.asarray(owner_mask(mx0, my0, mx1 - mx0, my1 - my0), bool)
        if big.shape != (my1 - my0, mx1 - mx0):
            raise ValueError(f"owner_mask returned {big.shape} for a {my1 - my0}x{mx1 - mx0} window")
    else:
        full = np.asarray(owner_mask, bool)
        if full.shape != (H, W):
            raise ValueError(f"owner_mask is {full.shape}, the image is {(H, W)}")
        big = full[my0:my1, mx0:mx1]
    er = binary_erosion(big, structure=np.ones((3, 3), bool), border_value=0)
    return er[y0 - my0:y0 - my0 + h, x0 - mx0:x0 - mx0 + w]


def film_masks(cache, cam: str, frame: int, *, boxed_frames=None):
    """The person masks of one camera frame (segment.person_masks.FrameMasks) from ``cache``
    (a MaskCache), keyed by the camera's OWN frame.

    A frame the cache lacks is an error with the command that makes it, unless ``boxed_frames``
    (the set of this camera's frames with a tracked box in tracks.parquet) says nobody was tracked
    on it: scripts/05w writes no file for such a frame, and no pixel there belongs to anyone."""
    from nfl_gsplat.errors import SetupError
    from nfl_gsplat.segment.person_masks import FrameMasks

    fm = cache.read(cam, int(frame))
    if fm is not None:
        return fm
    if boxed_frames is not None and int(frame) not in boxed_frames:
        return FrameMasks(cam=str(cam), frame=int(frame), shape=(0, 0), model=cache.model)
    raise SetupError(f"no person masks for {cam} frame {int(frame)} in {cache.root}; run "
                     f"scripts/05w_person_masks.py --play-dir <play-dir> --model {cache.model} first "
                     "(stride 1, or one whose grid covers this frame)")
