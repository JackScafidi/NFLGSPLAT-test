"""Synthetic bodies and cameras for the raster, appearance and team-texture tests (no SMPL-X).

``cam`` and ``ellipsoid`` are the helpers of tests/test_raster.py; ``film`` paints a synthetic frame by
rasterising known per-vertex colours, so a test knows the true colour behind every pixel."""
from __future__ import annotations

import numpy as np

from nfl_gsplat.render import raster as rs


def cam(centre, f=400.0, target=(0.0, 0.0, 1.0), w=320, h=240):
    """A pinhole camera at ``centre`` looking at ``target`` (world z up), OpenCV axes."""
    centre = np.asarray(centre, float)
    fwd = np.asarray(target, float) - centre
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    R = np.vstack([right, down, fwd])
    K = np.array([[f, 0, w / 2.0], [0, f, h / 2.0], [0, 0, 1.0]])
    return K, R, -R @ centre


def ellipsoid(radii=(0.25, 0.15, 0.9), centre=(0.0, 0.0, 0.9), n_lat=48, n_lon=64):
    """A closed UV-sphere ellipsoid: a body-sized stand-in for SMPL-X. Faces wind counter-clockwise
    seen from outside (the right-hand normal points out, as SMPL-X's do and as
    mesh_to_gaussians.vertex_normals assumes; tests/test_raster.py's copy winds the other way, which
    the rasteriser does not care about). Symmetric under x -> -x when ``n_lon`` is even."""
    lat = np.linspace(0, np.pi, n_lat + 1)[1:-1]
    lon = np.linspace(0, 2 * np.pi, n_lon, endpoint=False)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    ring = np.stack([np.sin(la) * np.cos(lo), np.sin(la) * np.sin(lo), np.cos(la)], -1).reshape(-1, 3)
    v = np.vstack([[0, 0, 1.0], ring, [0, 0, -1.0]]) * np.asarray(radii) + np.asarray(centre)
    top, bot = 0, len(v) - 1
    idx = lambda i, j: 1 + i * n_lon + (j % n_lon)   # noqa: E731
    f = []
    for j in range(n_lon):
        f.append([top, idx(0, j + 1), idx(0, j)])
        f.append([bot, idx(n_lat - 2, j), idx(n_lat - 2, j + 1)])
    for i in range(n_lat - 2):
        for j in range(n_lon):
            a, b, c, d = idx(i, j), idx(i, j + 1), idx(i + 1, j), idx(i + 1, j + 1)
            f += [[a, b, d], [a, d, c]]
    return v, np.asarray(f, np.int64)[:, ::-1].copy()


def film(meshes, colours, K, R, t, w, h, background=(0.2, 0.5, 0.2)):
    """``(image [h, w, 3] float in [0, 1], Fragments)``: the meshes drawn with per-vertex ``colours``
    (barycentric interpolation at every pixel) over a flat ``background``."""
    frags = rs.rasterize(meshes, K, R, t, (0, 0, w, h))
    img = np.empty((h, w, 3), np.float64)
    img[:] = np.asarray(background, float)
    for b, ((_, faces), col) in enumerate(zip(meshes, colours)):
        rows, cols = np.nonzero(frags.body == b)
        f = np.asarray(faces)[frags.face[rows, cols]]
        bw = frags.bary[rows, cols].astype(np.float64)
        img[rows, cols] = (np.asarray(col, float)[f] * bw[:, :, None]).sum(1)
    return img, frags
