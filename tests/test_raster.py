"""The z-buffer must give each pixel the nearest surface, exactly, and leave no pinholes in a closed mesh."""
import time

import numpy as np
import pytest

from nfl_gsplat.render import raster as rs

W, H = 320, 240


def cam(centre, f=400.0, target=(0.0, 0.0, 1.0), w=W, h=H):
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
    """A closed UV-sphere ellipsoid: a body-sized stand-in for SMPL-X with outward-facing triangles."""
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
    return v, np.asarray(f, np.int64)


def quad(x0, x1, z0, z1, y):
    """A rectangle in the plane y = const, facing -y."""
    v = np.array([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]], float)
    return v, np.array([[0, 1, 2], [0, 2, 3]])


def brute_inside(tri_uv, w, h):
    """Reference: every pixel centre tested against the triangle with sympy-free exact edge signs."""
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    p = np.stack([cols, rows], -1).astype(float)
    a, b, c = tri_uv

    def edge(p0, p1):
        return (p1[0] - p0[0]) * (p[..., 1] - p0[1]) - (p1[1] - p0[1]) * (p[..., 0] - p0[0])

    e = np.stack([edge(a, b), edge(b, c), edge(c, a)])
    return (e >= 0).all(0) | (e <= 0).all(0)


def test_one_triangle_covers_exactly_the_pixel_centres_inside_it():
    K, R, t = cam([0.0, -6.0, 1.0])
    v = np.array([[-0.8, 0.0, 0.2], [0.9, 0.0, 0.5], [0.1, 0.0, 1.9]])
    frags = rs.rasterize([(v, np.array([[0, 1, 2]]))], K, R, t, (0, 0, W, H))
    uv, _ = rs.project(v, K, R, t)
    ref = brute_inside(uv, W, H)
    got = frags.mask(0)
    # only pixel centres within rounding of an edge may differ
    assert (got != ref).sum() <= 2
    assert ref.sum() > 1000


def test_the_nearer_surface_wins_whatever_the_order():
    K, R, t = cam([0.0, -6.0, 1.0])
    far = quad(-1.0, 1.0, 0.0, 2.0, 1.0)
    near = quad(-0.3, 0.3, 0.5, 1.5, -1.0)
    for meshes, near_idx in (([far, near], 1), ([near, far], 0)):
        frags = rs.rasterize(meshes, K, R, t, (0, 0, W, H))
        uv, _ = rs.project(np.array([[0.0, -1.0, 1.0]]), K, R, t)
        r, c = int(round(uv[0, 1])), int(round(uv[0, 0]))
        assert frags.body[r, c] == near_idx
        assert np.isclose(frags.depth[r, c], 5.0, atol=1e-4)
        # the far quad is still seen around the near one
        assert frags.mask(1 - near_idx).sum() > frags.mask(near_idx).sum()


def test_barycentrics_are_perspective_correct():
    """The interpolated world point under every pixel projects back onto that pixel's centre."""
    K, R, t = cam([2.0, -5.0, 3.0])                       # oblique: depth varies across each face
    v, f = ellipsoid()
    frags = rs.rasterize([(v, f)], K, R, t, (0, 0, W, H))
    uv, pts = rs.surface_points(frags, 0, v, f)
    back, z = rs.project(pts, K, R, t)
    assert len(uv) > 2000
    # exact for planar triangles; the depth buffer is float32
    assert np.abs(back - uv).max() < 1e-3
    rows, cols = (uv[:, 1]).astype(int), (uv[:, 0]).astype(int)
    assert np.allclose(z, frags.depth[rows, cols], rtol=1e-5)


def test_a_closed_mesh_has_no_pinholes_and_the_right_area():
    K, R, t = cam([0.0, -8.0, 0.9], target=(0.0, 0.0, 0.9))
    v, f = ellipsoid(radii=(0.5, 0.5, 0.5), n_lat=64, n_lon=96)
    frags = rs.rasterize([(v, f)], K, R, t, (0, 0, W, H))
    m = frags.mask(0)
    # no pixel inside the silhouette is empty: fill holes and compare
    import scipy.ndimage as ndi

    assert (ndi.binary_fill_holes(m) & ~m).sum() == 0
    # area: a sphere of radius r at distance d projects to a disc of radius f r / sqrt(d^2 - r^2)
    r_px = 400.0 * 0.5 / np.sqrt(8.0 ** 2 - 0.5 ** 2)
    assert abs(m.sum() / (np.pi * r_px ** 2) - 1) < 0.03


def test_a_crop_is_the_same_as_cutting_the_full_frame():
    K, R, t = cam([1.0, -6.0, 1.5])
    meshes = [ellipsoid(centre=(0.0, 0.0, 0.9)), ellipsoid(centre=(0.3, 0.6, 0.9))]
    full = rs.rasterize(meshes, K, R, t, (0, 0, W, H))
    x0, y0, w, h = 140, 60, 70, 150
    part = rs.rasterize(meshes, K, R, t, (x0, y0, w, h))
    assert np.array_equal(part.body, full.body[y0:y0 + h, x0:x0 + w])
    assert np.array_equal(part.face, full.face[y0:y0 + h, x0:x0 + w])
    assert np.allclose(part.depth, full.depth[y0:y0 + h, x0:x0 + w])


def test_chunking_does_not_change_the_answer():
    K, R, t = cam([1.0, -6.0, 1.5])
    meshes = [ellipsoid(centre=(0.0, 0.0, 0.9)), ellipsoid(centre=(0.3, 0.6, 0.9))]
    a = rs.rasterize(meshes, K, R, t, (0, 0, W, H))
    b = rs.rasterize(meshes, K, R, t, (0, 0, W, H), max_pairs=500)
    assert np.array_equal(a.body, b.body)
    assert np.array_equal(a.face, b.face)
    assert np.allclose(a.bary, b.bary)


def test_triangles_at_or_behind_the_near_plane_are_dropped():
    K, R, t = cam([0.0, -6.0, 1.0])
    v = np.array([[-1.0, -6.05, 0.5], [1.0, -6.05, 0.5], [0.0, -6.05, 1.5]])    # 5 cm in front of the camera
    frags = rs.rasterize([(v, np.array([[0, 1, 2]]))], K, R, t, (0, 0, W, H))
    assert not frags.covered().any()


def test_an_arm_across_the_torso_hides_the_torso_vertices_behind_it():
    """The visibility test the old sampling lacked: front-facing torso vertices behind an arm are unseen."""
    K, R, t = cam([0.0, -10.0, 1.0])
    torso = ellipsoid(radii=(0.25, 0.15, 0.4), centre=(0.0, 0.0, 1.2))
    arm = ellipsoid(radii=(0.35, 0.05, 0.05), centre=(0.0, -0.25, 1.2))         # in front, across the chest
    frags = rs.rasterize([torso, arm], K, R, t, (0, 0, W, H))
    vis = rs.visible_vertices(frags, 0, torso[1], len(torso[0]), vertices=torso[0], K=K, R=R, t=t)
    behind = (np.abs(torso[0][:, 2] - 1.2) < 0.02) & (np.abs(torso[0][:, 0]) < 0.15) & (torso[0][:, 1] < 0)
    front_free = (torso[0][:, 2] > 1.4 - 0.12) & (torso[0][:, 2] < 1.4 - 0.05) & (torso[0][:, 1] < -0.05)
    assert behind.sum() >= 3 and front_free.sum() >= 3
    assert not vis[behind].any()
    assert vis[front_free].all()
    # the back of the torso is never seen
    assert not vis[torso[0][:, 1] > 0.1].any()


@pytest.mark.parametrize("n_bodies", [22])
def test_a_full_broadcast_frame_is_fast_enough(n_bodies):
    """22 body-sized meshes of SMPL-X's face count in a 1280x720 frame from 50 m: a budget, not a benchmark."""
    w, h = 1280, 720
    K, R, t = cam([0.0, -50.0, 15.0], f=1800.0, target=(0.0, 0.0, 1.0), w=w, h=h)
    rng = np.random.default_rng(0)
    meshes = []
    for _ in range(n_bodies):
        c = (rng.uniform(-8, 8), rng.uniform(-5, 5), 0.9)
        meshes.append(ellipsoid(centre=c, n_lat=102, n_lon=103))        # ~21k faces, like SMPL-X
    assert 20_000 < len(meshes[0][1]) < 22_000
    t0 = time.perf_counter()
    frags = rs.rasterize(meshes, K, R, t, (0, 0, w, h))
    dt = time.perf_counter() - t0
    assert frags.covered().sum() > 0
    assert dt < 5.0, f"{dt:.2f} s"
