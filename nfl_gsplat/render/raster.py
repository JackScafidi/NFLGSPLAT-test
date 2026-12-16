"""Z-buffered triangle rasteriser: which body, which face and which point of it every pixel sees.

WHY. Two things need to know what a camera actually SEES of the posed meshes, not just where their
vertices project:

- the silhouette ruler (eval.silhouette): a drawn body's visible silhouette against the film's
  person mask, with the other drawn bodies in front of it taken into account;
- footage textures (compositing.appearance, compositing.team_texture): a vertex that projects onto
  the torso's pixels is not seen if an arm, or another player, is in front of it. The old sampling
  tested only the normal against the viewing ray, so an arm across the chest and a teammate running
  past both painted onto the jersey (render review N1).

The splatter cannot answer either question: its transmittance mixes every Gaussian along the ray. A
mesh z-buffer answers both exactly and costs a fraction of a splat render.

WHAT. ``rasterize`` takes any number of ``(vertices [V, 3], faces [F, 3])`` world meshes and one
pinhole camera (``x_cam = R x + t``, pixels ``K x_cam``, the solved broadcast camera's convention) and
returns per-pixel ``Fragments`` over a crop: the nearest mesh, its face, the perspective-correct
barycentric weights of the point on that face, and the camera depth. Pixel ``(row r, col c)`` of the
crop samples the image point ``u = x0 + c, v = y0 + r``: pixel centres at integer coordinates, as
OpenCV's K (and therefore ``cameras.npz``) assume.

A pixel is covered by a triangle when its centre lies inside or on the triangle's edges. Meshes are
watertight, so a pixel centre on a shared edge is claimed by both triangles at the same depth and
the z-buffer keeps one of them; no pixel inside a closed surface is left empty.

COST. Triangle-pixel candidate pairs are enumerated from each triangle's pixel bounding box and
resolved in chunks of at most ``max_pairs`` pairs, so memory stays bounded whatever the camera
distance. At broadcast scale (players 100-200 px tall) a SMPL-X face covers about one pixel centre
or none, so the cost is linear in the face count: 22 bodies and 460k faces in one 1280x720 frame
take well under a second on the CPU (see tests/test_raster.py's timing test).

Triangles with a vertex closer than ``near`` metres (or behind the camera) are dropped rather than
clipped: in a broadcast camera no player is nearer than tens of metres, so a mesh at the near plane
is an error upstream, not something to draw.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

NEAR_M: float = 0.1
# Candidate (triangle, pixel) pairs resolved at once. 4M pairs is ~200 MB of temporaries.
MAX_PAIRS: int = 4_000_000
# A pixel centre this far outside an edge (in barycentric units) still counts as inside. Without it a
# centre exactly on a shared edge can fall outside BOTH triangles by rounding and leave a pinhole.
EDGE_EPS: float = 1e-9


@dataclass(frozen=True)
class Fragments:
    """What a crop of the camera sees. Arrays are ``[H, W]`` over the crop; ``(x0, y0)`` is the crop's
    top-left pixel in the image. ``body`` is the index into the meshes passed to ``rasterize`` (-1
    where no mesh is seen), ``face`` the face index within that mesh (-1 empty), ``bary`` the
    perspective-correct barycentric weights ``[H, W, 3]`` of the seen point on that face (0 empty)
    and ``depth`` its camera z in metres (inf empty)."""
    x0: int
    y0: int
    body: np.ndarray
    face: np.ndarray
    bary: np.ndarray
    depth: np.ndarray

    @property
    def shape(self) -> tuple[int, int]:
        return self.body.shape

    def mask(self, b: int) -> np.ndarray:
        """``[H, W]`` bool: the pixels where mesh ``b`` is the nearest surface (its visible silhouette)."""
        return self.body == int(b)

    def covered(self) -> np.ndarray:
        """``[H, W]`` bool: any mesh seen."""
        return self.body >= 0


def project(vertices, K, R, t) -> tuple[np.ndarray, np.ndarray]:
    """``(uv [V, 2], z [V])`` of world points in a pinhole camera; uv is NaN where z <= 0."""
    X = np.asarray(vertices, np.float64).reshape(-1, 3)
    Xc = X @ np.asarray(R, np.float64).T + np.asarray(t, np.float64).reshape(1, 3)
    z = Xc[:, 2]
    p = Xc @ np.asarray(K, np.float64).T
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = p[:, :2] / p[:, 2:3]
    uv[~(z > 0)] = np.nan
    return uv, z


def _triangles(meshes, K, R, t, x0, y0, near):
    """Per kept triangle: body index, face index, crop-space corners ``[T, 3, 2]`` and depths ``[T, 3]``."""
    bodies, fidx, corners, depths = [], [], [], []
    for b, (verts, faces) in enumerate(meshes):
        faces = np.asarray(faces, np.int64)
        if len(faces) == 0:
            continue
        uv, z = project(verts, K, R, t)
        uv = uv - np.array([x0, y0], np.float64)
        tri_uv = uv[faces]                                      # [F, 3, 2]
        tri_z = z[faces]                                        # [F, 3]
        ok = (tri_z > near).all(axis=1) & np.isfinite(tri_uv).all(axis=(1, 2))
        k = np.flatnonzero(ok)
        bodies.append(np.full(len(k), b, np.int32))
        fidx.append(k.astype(np.int32))
        corners.append(tri_uv[k])
        depths.append(tri_z[k])
    if not bodies:
        return (np.zeros(0, np.int32), np.zeros(0, np.int32), np.zeros((0, 3, 2)), np.zeros((0, 3)))
    return np.concatenate(bodies), np.concatenate(fidx), np.concatenate(corners), np.concatenate(depths)


def rasterize(meshes: Sequence, K, R, t, crop, *, near: float = NEAR_M,
              max_pairs: int = MAX_PAIRS) -> Fragments:
    """Z-buffer ``meshes`` (``[(vertices [V, 3], faces [F, 3]), ...]``, world metres) through the camera
    ``(K, R, t)`` over ``crop = (x0, y0, w, h)`` in image pixels. See the module docstring."""
    x0, y0, w, h = (int(round(v)) for v in crop)
    if w <= 0 or h <= 0:
        raise ValueError(f"empty crop {crop}")
    body_buf = np.full(h * w, -1, np.int32)
    face_buf = np.full(h * w, -1, np.int32)
    bary_buf = np.zeros((h * w, 3), np.float32)
    depth_buf = np.full(h * w, np.inf, np.float64)

    tb, tf, tc, tz = _triangles(meshes, K, R, t, x0, y0, near)
    if len(tb):
        # pixel-centre bounding box of every triangle, clipped to the crop
        lo = np.ceil(tc.min(axis=1) - 1e-9)
        hi = np.floor(tc.max(axis=1) + 1e-9)
        xlo = np.clip(lo[:, 0], 0, w - 1).astype(np.int64)
        xhi = np.clip(hi[:, 0], 0, w - 1).astype(np.int64)
        ylo = np.clip(lo[:, 1], 0, h - 1).astype(np.int64)
        yhi = np.clip(hi[:, 1], 0, h - 1).astype(np.int64)
        nx = np.where((hi[:, 0] >= 0) & (lo[:, 0] <= w - 1), xhi - xlo + 1, 0)
        ny = np.where((hi[:, 1] >= 0) & (lo[:, 1] <= h - 1), yhi - ylo + 1, 0)
        nx = np.maximum(nx, 0)
        ny = np.maximum(ny, 0)
        # signed doubled area; degenerate (edge-on) triangles cover nothing
        e1 = tc[:, 1] - tc[:, 0]
        e2 = tc[:, 2] - tc[:, 0]
        area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        count = nx * ny
        count[np.abs(area) < 1e-12] = 0
        keep = np.flatnonzero(count > 0)
        # chunk boundaries so that each chunk has at most max_pairs candidate pairs (a single triangle
        # larger than that is a chunk of its own; clipping bounds it by the crop's area)
        csum = np.cumsum(count[keep])
        start = 0
        while start < len(keep):
            base = csum[start - 1] if start > 0 else 0
            stop = int(np.searchsorted(csum, base + max_pairs, side="right"))
            stop = max(stop, start + 1)
            _resolve(keep[start:stop], tb, tf, tc, tz, area, xlo, ylo, nx, count, w,
                     body_buf, face_buf, bary_buf, depth_buf)
            start = stop

    depth = depth_buf.astype(np.float32).reshape(h, w)
    return Fragments(x0=x0, y0=y0, body=body_buf.reshape(h, w), face=face_buf.reshape(h, w),
                     bary=bary_buf.reshape(h, w, 3), depth=depth)


def _resolve(idx, tb, tf, tc, tz, area, xlo, ylo, nx, count, w, body_buf, face_buf, bary_buf, depth_buf):
    """Test one chunk of triangles' candidate pixels and merge the nearest hits into the buffers."""
    n = count[idx]
    tri = np.repeat(idx, n)                                     # triangle of every candidate pair
    first = np.repeat(np.cumsum(n) - n, n)
    local = np.arange(len(tri)) - first                         # pair index within its triangle's box
    cols = nx[tri]
    px = xlo[tri] + local % cols
    py = ylo[tri] + local // cols
    p0 = tc[tri, 0]
    d = np.stack([px - p0[:, 0], py - p0[:, 1]], axis=1)        # pixel centre relative to corner 0
    e1 = tc[tri, 1] - p0
    e2 = tc[tri, 2] - p0
    a = area[tri]
    l1 = (d[:, 0] * e2[:, 1] - d[:, 1] * e2[:, 0]) / a
    l2 = (e1[:, 0] * d[:, 1] - e1[:, 1] * d[:, 0]) / a
    l0 = 1.0 - l1 - l2
    inside = (l0 >= -EDGE_EPS) & (l1 >= -EDGE_EPS) & (l2 >= -EDGE_EPS)
    if not inside.any():
        return
    tri, px, py = tri[inside], px[inside], py[inside]
    lam = np.clip(np.stack([l0[inside], l1[inside], l2[inside]], axis=1), 0.0, 1.0)
    # perspective-correct: screen-space weights are linear in 1/z, not in z
    q = lam / tz[tri]
    s = q.sum(axis=1)
    bary = q / s[:, None]
    depth = 1.0 / s
    pix = py * w + px
    order = np.lexsort((depth, pix))                            # by pixel, nearest first
    pix_s = pix[order]
    head = np.ones(len(order), bool)
    head[1:] = pix_s[1:] != pix_s[:-1]
    win = order[head]
    pw = pix[win]
    closer = depth[win] < depth_buf[pw]
    win, pw = win[closer], pw[closer]
    depth_buf[pw] = depth[win]
    body_buf[pw] = tb[tri[win]]
    face_buf[pw] = tf[tri[win]]
    bary_buf[pw] = bary[win]


def surface_points(frags: Fragments, b: int, vertices, faces) -> tuple[np.ndarray, np.ndarray]:
    """``(pixels [N, 2] as (u, v) image coordinates, world points [N, 3])`` of mesh ``b``'s visible
    surface: at every pixel of its silhouette, the barycentric combination of the seen face's
    vertices. ``vertices`` and ``faces`` are mesh ``b``'s as passed to ``rasterize``."""
    rows, cols = np.nonzero(frags.body == int(b))
    if len(rows) == 0:
        return np.zeros((0, 2)), np.zeros((0, 3))
    f = np.asarray(faces, np.int64)[frags.face[rows, cols]]
    V = np.asarray(vertices, np.float64)
    w = frags.bary[rows, cols].astype(np.float64)
    pts = (V[f] * w[:, :, None]).sum(axis=1)
    uv = np.stack([cols + frags.x0, rows + frags.y0], axis=1).astype(np.float64)
    return uv, pts


def visible_faces(frags: Fragments, b: int, n_faces: int) -> np.ndarray:
    """``[n_faces]`` bool: the faces of mesh ``b`` that own at least one pixel centre."""
    out = np.zeros(int(n_faces), bool)
    f = frags.face[frags.body == int(b)]
    out[f] = True
    return out


def visible_vertices(frags: Fragments, b: int, faces, n_vertices: int, *, vertices=None,
                     K=None, R=None, t=None, tol_m: float = 0.02) -> np.ndarray:
    """``[n_vertices]`` bool: the vertices of mesh ``b`` that the camera sees.

    Default: a vertex is seen when a face that uses it owns a pixel centre. At broadcast scale many
    SMPL-X faces are smaller than a pixel and own none, so with ``vertices, K, R, t`` given a vertex
    is ALSO seen when it projects into the crop onto a pixel whose z-buffer depth is no nearer than its
    own depth minus ``tol_m`` and the pixel belongs to mesh ``b`` (the classic shadow-map test:
    ``tol_m`` absorbs the depth difference across a pixel of a curved surface)."""
    faces = np.asarray(faces, np.int64)
    out = np.zeros(int(n_vertices), bool)
    vf = visible_faces(frags, b, len(faces))
    out[faces[vf].ravel()] = True
    if vertices is not None:
        uv, z = project(vertices, K, R, t)
        h, w = frags.shape
        c = np.rint(uv[:, 0] - frags.x0)
        r = np.rint(uv[:, 1] - frags.y0)
        ok = np.isfinite(c) & np.isfinite(r) & (c >= 0) & (c < w) & (r >= 0) & (r < h)
        k = np.flatnonzero(ok)
        rr, cc = r[k].astype(np.int64), c[k].astype(np.int64)
        seen = (frags.body[rr, cc] == int(b)) & (z[k] <= frags.depth[rr, cc] + tol_m)
        out[k[seen]] = True
    return out
