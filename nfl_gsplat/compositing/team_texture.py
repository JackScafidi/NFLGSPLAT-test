"""Pooled team textures (F05): one kit per team, pooled from every player of the team in every frame of both films.

WHY. A per-player texture from the footage is starved: at 140 px a vertex gets one to three clean samples
over a play, and the fit's gain over the median is about zero (render.uniform's docstring). A synthetic kit
is clean but is a palette, not the film. Eleven players of a team wear the same kit, so pooling them gives
each texel 11 players x 2 cameras x hundreds of frames of evidence; what differs between them (numbers,
skin, a towel) is outvoted by the median or is put back per player (numbers are decals,
render.uniform.number_decal). Research ranks this, with the visibility test it needs, as the best
appearance gain per hour (swarm/render.md, F05; specs research-appearance section 4).

HOW, per camera frame (``frame_samples``):

1. Every drawn body is z-buffered once (render.raster) over the frame.
2. A pixel is evidence for body b when (a) the z-buffer says b is the nearest surface there, (b) the film's
   person masks give the pixel to b's player (segment.person_masks ``FrameMasks.labels == pid``, after a
   1 px erosion of that player's mask: at 140 px the boundary pixels are half turf; uncertain and other
   players' pixels never count), and (c) the surface faces the camera with ``cos >= MIN_COS`` (0.3; the
   colour at grazing angles is the silhouette's mix with whatever is behind it).
3. The pixel's film colour, decoded to linear light (``srgb_to_linear``), goes to the texels of the face
   point it sees (``TexelSpace.texels_of``), with weight ``cos^2 * mask_score * blur * bary``. This is
   inverse texture mapping (pixel -> surface point), not vertex point-sampling: every pixel of the player
   contributes once, wherever the mesh's vertices fall.

``blur`` is ``min(1, g / median_g)``, ``g`` the variance of the Laplacian of the player's crop (grey,
display values), the median over the play per (camera, team): a motion-blurred frame counts less
(Waechter et al. ECCV 2014 use the gradient energy over a face's projection for the same reason). The
median must be known before the first sample is weighted, so scripts/05x makes a cheap first pass over the
frames that reads only the film and the mask boxes (no meshes); per (camera, team) because the cameras'
zoom and the kits' contrast against the turf differ.

TEXEL SPACE. ``VertexTexels``: the shared SMPL-X template's vertices are the texels (every body has the
template's topology, so vertex index = texel) and a pixel goes to the seen face's three vertices by its
barycentric weights. On the torso the template's vertex spacing is about 2 cm, which is about one film
pixel at 140 px, so per-vertex texels are at the resolution the film supports. A UV atlas can replace it
behind the same ``texels_of(faces_idx, bary) -> (texel [N, k], weight [N, k])``: a UV texel space would map
the face point to its uv by the face's uv corners and return the four bilinear texels. It is not
implemented because the SMPL-X UV OBJ is under the SMPL-X model licence and is not in the repo.

ESTIMATE. A weighted median per texel per channel (robust to the frames where someone else's arm or a wrong
pose paints the texel), streamed through fixed histograms (``HistogramMedian``) so memory does not grow
with frames: ``N_BINS`` = 64 bins per channel, float32 weights, 10475 texels x 3 x 64 x 4 B = 8 MB per
team. The bins are uniform in the DISPLAY-encoded value, not in linear light: a per-channel median commutes
with any monotone per-channel curve, so the median is the same, and uniform encoded bins spend their
resolution where the eye does (64 linear bins would be 0.13 wide in encoded value near black, which is the
whole of the Ravens' purple). Within the crossing bin the median is interpolated linearly, so it is within
one bin (1/64 encoded, ~4 8-bit levels) of the exact weighted median (``weighted_median``).

NUMBERS. A team median over different numbers is the jersey colour with a smear, so the number window on
the back and front (render.uniform.number_window) is left out of the pool and filled with the team's pooled
jersey colour; numbers go back on as per-player decals (05k --numbers).

UNSEEN TEXELS (total weight below ``MIN_SEEN_WEIGHT``) are filled, in order (``fill_unseen``), by
(1) left/right mirror symmetry of the template (``mirror_map``: the nearest vertex to (-x, y, z)); (2) mesh
diffusion from known neighbours within the same uniform region (render.uniform.regions), so jersey never
bleeds into pants or skin: a front fill then Jacobi relaxation of the Laplace equation with the known
texels fixed; (3) the kit's region colour (render.uniform KITS via dress) for what no evidence reaches. The
counts of each are reported.

COLOUR SPACES. Everything is pooled and filled in linear light (the sRGB EOTF; the broadcast is BT.709,
whose display EOTF BT.1886 is close to it, research-appearance section 6). The saved ``colour`` is encoded
back to display values, because mesh_to_gaussians' colours are written straight to 8-bit by the renderer
(05k: ``255 * img``) with no transfer curve: they are display-encoded whatever its docstring calls them.
``colour_linear`` is saved too, for a linear-light renderer later.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from nfl_gsplat.utils.io import atomic_npz

MIN_COS: float = 0.3
N_BINS: int = 64
# A texel with less total weight than this is unseen: about one frontal, sharp, confidently masked pixel.
MIN_SEEN_WEIGHT: float = 1.0
# The template's mirror vertex must lie this close to the reflected point (SMPL-X's template is symmetric
# to well under a millimetre; the slack is for synthetic meshes and float noise).
MIRROR_TOL_M: float = 0.01
# Jacobi sweeps of the Laplace relaxation after the diffusion front (the torso is ~40 vertices across).
DIFFUSE_ITERS: int = 200
BOX_MARGIN_PX: int = 2
# Rec. 709 luma weights, for the sharpness measure's grey.
LUMA_709 = (0.2126, 0.7152, 0.0722)

FILL_SEEN, FILL_MIRROR, FILL_DIFFUSION, FILL_KIT, FILL_NUMBER = 0, 1, 2, 3, 4
FILL_NAMES = {FILL_SEEN: "seen", FILL_MIRROR: "mirror", FILL_DIFFUSION: "diffusion", FILL_KIT: "kit",
              FILL_NUMBER: "number window"}
TEAM_FILE = "team_{team}.npz"
_TEAM_RE = re.compile(r"^[A-Za-z0-9_-]+$")


# ---- colour ------------------------------------------------------------------------------------------

def srgb_to_linear(c) -> np.ndarray:
    """Linear light from sRGB-encoded values in [0, 1] (uint8 is read as /255): the IEC 61966-2-1 EOTF,
    with ``<=`` at the knee (csswg-drafts #9467)."""
    a = np.asarray(c)
    x = a.astype(np.float64) / 255.0 if a.dtype == np.uint8 else np.asarray(a, np.float64)
    return np.where(x <= 0.04045, x / 12.92, ((np.maximum(x, 0.04045) + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c) -> np.ndarray:
    """sRGB-encoded values in [0, 1] from linear light (clipped to [0, 1] first)."""
    x = np.clip(np.asarray(c, np.float64), 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 0.0031308) ** (1 / 2.4) - 0.055)


# ---- texel space -------------------------------------------------------------------------------------

class TexelSpace(Protocol):
    """Where a seen surface point's colour goes: ``texels_of(faces_idx [N], bary [N, 3])`` returns the
    texel indices ``[N, k]`` and their weights ``[N, k]`` (summing to 1 per row)."""
    n_texels: int

    def texels_of(self, faces_idx, bary) -> tuple[np.ndarray, np.ndarray]: ...


class VertexTexels:
    """Per-vertex texels of a shared template: a face point goes to the face's three vertices by its
    barycentric weights (see the module docstring)."""

    def __init__(self, faces, n_vertices: int):
        self.faces = np.asarray(faces, np.int64)
        self.n_texels = int(n_vertices)

    def texels_of(self, faces_idx, bary) -> tuple[np.ndarray, np.ndarray]:
        return self.faces[np.asarray(faces_idx, np.int64)], np.asarray(bary, np.float64)


# ---- robust per-texel estimate -----------------------------------------------------------------------

def _bin_of(lin, n_bins: int) -> np.ndarray:
    return np.clip(np.floor(linear_to_srgb(lin) * n_bins), 0, n_bins - 1).astype(np.int64)


class HistogramMedian:
    """Streaming per-texel, per-channel weighted median of linear-light colours through fixed histograms
    over the display-encoded value (see the module docstring). Memory is ``n_texels x channels x n_bins``
    float32, whatever the number of observations."""

    def __init__(self, n_texels: int, n_channels: int = 3, n_bins: int = N_BINS):
        self.n_bins = int(n_bins)
        self.n_channels = int(n_channels)
        self.hist = np.zeros((int(n_texels), self.n_channels, self.n_bins), np.float32)
        self.weight = np.zeros(int(n_texels), np.float64)

    def add(self, texel, lin, w) -> None:
        """Add observations: ``texel [M]`` indices, ``lin [M, C]`` linear colours, ``w [M]`` weights.
        Non-finite colours and non-positive weights are skipped."""
        texel = np.asarray(texel, np.int64).ravel()
        lin = np.asarray(lin, np.float64).reshape(len(texel), self.n_channels)
        w = np.asarray(w, np.float64).ravel()
        ok = (w > 0) & np.isfinite(w) & np.isfinite(lin).all(1)
        if not ok.any():
            return
        texel, lin, w = texel[ok], lin[ok], w[ok]
        b = _bin_of(lin, self.n_bins)                                            # [M, C]
        flat = (texel[:, None] * self.n_channels + np.arange(self.n_channels)) * self.n_bins + b
        np.add.at(self.hist.reshape(-1), flat.ravel(), np.repeat(w, self.n_channels).astype(np.float32))
        np.add.at(self.weight, texel, w)

    def median(self) -> np.ndarray:
        """``[T, C]`` linear-light weighted medians; NaN where a texel has no observation."""
        h = self.hist.astype(np.float64)
        cum = np.cumsum(h, axis=2)
        tot = cum[..., -1]
        half = 0.5 * tot
        b = np.argmax(cum >= half[..., None], axis=2)                             # first bin reaching half
        take = lambda a, i: np.take_along_axis(a, i[..., None], axis=2)[..., 0]   # noqa: E731
        prev = np.where(b > 0, take(cum, np.maximum(b - 1, 0)), 0.0)
        hb = take(h, b)
        with np.errstate(divide="ignore", invalid="ignore"):
            frac = np.where(hb > 0, (half - prev) / hb, 0.5)
        enc = (b + np.clip(frac, 0.0, 1.0)) / self.n_bins
        out = srgb_to_linear(enc)
        out[tot <= 0] = np.nan
        return out


def weighted_median(values, weights) -> np.ndarray:
    """Exact per-channel weighted median of ``values [N]`` or ``[N, C]``: the smallest value whose
    cumulative weight reaches half the total. The reference ``HistogramMedian`` is tested against."""
    v = np.asarray(values, np.float64)
    squeeze = v.ndim == 1
    v = v.reshape(len(v), -1)
    w = np.asarray(weights, np.float64).ravel()
    out = np.empty(v.shape[1])
    for c in range(v.shape[1]):
        o = np.argsort(v[:, c], kind="stable")
        cw = np.cumsum(w[o])
        out[c] = v[o[np.searchsorted(cw, 0.5 * cw[-1], side="left")], c]
    return out[0] if squeeze else out


# ---- pixels -> samples -------------------------------------------------------------------------------

@dataclass
class PixelSamples:
    """One body's evidence in one camera frame: the face and barycentric point each pixel sees, the
    pixel's linear colour and its weight."""
    pid: int
    face: np.ndarray        # [N]
    bary: np.ndarray        # [N, 3]
    rgb: np.ndarray         # [N, 3] linear light
    weight: np.ndarray      # [N]

    def __len__(self) -> int:
        return len(self.face)


def sharpness(grey) -> float:
    """Variance of the 3x3 Laplacian of a grey crop (display values); NaN for a crop under 3x3."""
    from scipy.ndimage import laplace

    g = np.asarray(grey, np.float64)
    if g.ndim != 2 or min(g.shape) < 3:
        return float("nan")
    return float(laplace(g, mode="nearest")[1:-1, 1:-1].var())


def grey(rgb) -> np.ndarray:
    """Rec. 709 luma of display-encoded RGB ``[..., 3]`` (uint8 is read as /255)."""
    a = np.asarray(rgb)
    x = a.astype(np.float64) / 255.0 if a.dtype == np.uint8 else np.asarray(a, np.float64)
    return x @ np.asarray(LUMA_709)


def check_mask_shape(frame_masks, img_shape, cam: str, frame: int) -> None:
    """Raise SetupError when a frame's person masks were made at another size than the video frame they are
    applied to (a mask cache from a rescaled or different clip would otherwise mark the wrong pixels as the
    player's). A frame with no masks carries no size and passes."""
    from nfl_gsplat.errors import SetupError

    if not frame_masks.masks:
        return
    got, want = tuple(int(v) for v in frame_masks.shape), (int(img_shape[0]), int(img_shape[1]))
    if got != want:
        raise SetupError(f"{cam} frame {frame}: the person masks are {got[1]}x{got[0]} but the video frame is "
                         f"{want[1]}x{want[0]}; rebuild them with scripts/05w_person_masks.py from this clip")


def blur_factor(g: float, median_g: float) -> float:
    """``min(1, g / median_g)``; 1 when either is unknown or the median is not positive."""
    if not (np.isfinite(g) and np.isfinite(median_g)) or median_g <= 0:
        return 1.0
    return float(min(1.0, g / median_g))


def frame_samples(meshes, pids, K, R, t, image_lin, frame_masks, *, pool=None, sharp=None,
                  min_cos: float = MIN_COS) -> dict[int, PixelSamples]:
    """The evidence of one camera frame, per pooled body (see the module docstring).

    ``meshes`` ``[(vertices [V, 3], faces [F, 3]), ...]`` are EVERY body drawn on the frame (all occlude),
    ``pids`` their player ids (the person masks' ids), ``image_lin`` the frame ``[H, W, 3]`` in linear light,
    ``frame_masks`` the frame's segment.person_masks.FrameMasks (the camera's own frame). ``pool`` is the
    set of pids to return samples for (default all); ``sharp`` ``{pid: blur factor}`` (default 1). The mask
    score is each player's ``BoxMask.score``."""
    from scipy.ndimage import binary_erosion

    from nfl_gsplat.compositing.mesh_to_gaussians import vertex_normals
    from nfl_gsplat.render import raster

    img = np.asarray(image_lin)
    H, W = img.shape[:2]
    pids = [int(p) for p in pids]
    if len(pids) != len(meshes):
        raise ValueError(f"{len(meshes)} meshes but {len(pids)} pids")
    want = set(pids) if pool is None else {int(p) for p in pool}
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    for v, _f in meshes:
        uv, z = raster.project(v, K, R, t)
        ok = np.isfinite(uv).all(1) & (z > 0)
        if ok.any():
            lo, hi = np.minimum(lo, uv[ok].min(0)), np.maximum(hi, uv[ok].max(0))
    if not np.isfinite(lo).all():
        return {}
    x0, y0 = int(max(np.floor(lo[0]) - BOX_MARGIN_PX, 0)), int(max(np.floor(lo[1]) - BOX_MARGIN_PX, 0))
    x1, y1 = int(min(np.ceil(hi[0]) + BOX_MARGIN_PX, W - 1)), int(min(np.ceil(hi[1]) + BOX_MARGIN_PX, H - 1))
    if x1 < x0 or y1 < y0:
        return {}
    w, h = x1 - x0 + 1, y1 - y0 + 1
    frags = raster.rasterize(meshes, K, R, t, (x0, y0, w, h))
    labels = frame_masks.labels(x0, y0, w, h)
    centre = -np.asarray(R, np.float64).T @ np.asarray(t, np.float64).reshape(3)
    out: dict[int, PixelSamples] = {}
    for i, pid in enumerate(pids):
        if pid not in want:
            continue
        rows, cols = np.nonzero(frags.body == i)
        if not len(rows):
            continue
        # the player's own film pixels, eroded by one pixel, over the body's box (+2 px so the erosion
        # at the box's edge is the mask's own)
        sy0, sx0 = max(rows.min() - 2, 0), max(cols.min() - 2, 0)
        sy1, sx1 = min(rows.max() + 3, h), min(cols.max() + 3, w)
        own = binary_erosion(labels[sy0:sy1, sx0:sx1] == pid, structure=np.ones((3, 3), bool), border_value=0)
        keep = own[rows - sy0, cols - sx0]
        if not keep.any():
            continue
        rows, cols = rows[keep], cols[keep]
        V = np.asarray(meshes[i][0], np.float64)
        F = np.asarray(meshes[i][1], np.int64)
        fidx = frags.face[rows, cols].astype(np.int64)
        bary = frags.bary[rows, cols].astype(np.float64)
        corner = F[fidx]                                                          # [N, 3]
        p = (V[corner] * bary[:, :, None]).sum(1)
        n = (vertex_normals(V, F)[corner] * bary[:, :, None]).sum(1)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        to_cam = centre[None, :] - p
        to_cam /= np.maximum(np.linalg.norm(to_cam, axis=1, keepdims=True), 1e-12)
        cos = (n * to_cam).sum(1)
        face_ok = cos >= min_cos
        if not face_ok.any():
            continue
        score = frame_masks.masks[pid].score if pid in frame_masks.masks else 1.0
        wgt = cos[face_ok] ** 2 * float(score) * float((sharp or {}).get(pid, 1.0))
        rgb = np.asarray(img[rows[face_ok] + y0, cols[face_ok] + x0], np.float64)
        out[pid] = PixelSamples(pid=pid, face=fidx[face_ok], bary=bary[face_ok], rgb=rgb, weight=wgt)
    return out


class TeamPool:
    """One team's histograms over a texel space, fed with ``PixelSamples``."""

    def __init__(self, texels: TexelSpace, n_bins: int = N_BINS):
        self.texels = texels
        self.acc = HistogramMedian(texels.n_texels, 3, n_bins)
        self.n_pixels = 0
        self.n_body_frames = 0

    def add(self, samples: PixelSamples, *, exclude=None) -> None:
        """Add one body-frame's samples; texels where ``exclude [T]`` is True get nothing."""
        if not len(samples):
            return
        idx, tw = self.texels.texels_of(samples.face, samples.bary)
        k = idx.shape[1]
        w = samples.weight[:, None] * tw
        if exclude is not None:
            w = np.where(np.asarray(exclude, bool)[idx], 0.0, w)
        self.acc.add(idx.ravel(), np.repeat(samples.rgb, k, axis=0), w.ravel())
        self.n_pixels += len(samples)
        self.n_body_frames += 1

    def estimate(self) -> tuple[np.ndarray, np.ndarray]:
        """``(colour [T, 3] linear, NaN where no evidence; total weight [T])``."""
        return self.acc.median(), self.acc.weight.copy()


# ---- filling what no camera saw ----------------------------------------------------------------------

def mirror_map(v_template, *, tol_m: float = MIRROR_TOL_M) -> np.ndarray:
    """``[V]`` int: each template vertex's left/right mirror (the nearest vertex to ``(-x, y, z)``), -1
    where none lies within ``tol_m``. The template is upright with x across the shoulders (SMPL-X)."""
    from scipy.spatial import cKDTree

    v = np.asarray(v_template, np.float64)
    d, j = cKDTree(v).query(v * np.array([-1.0, 1.0, 1.0]))
    j = np.asarray(j, np.int64)
    j[d > tol_m] = -1
    return j


def region_labels(regions: dict, n: int) -> np.ndarray:
    """``[n]`` int: the index (in sorted name order) of each vertex's region, -1 where none."""
    lab = np.full(int(n), -1, np.int64)
    for k, name in enumerate(sorted(regions)):
        lab[np.asarray(regions[name], bool)] = k
    return lab


def mesh_edges(faces) -> np.ndarray:
    """Unique undirected edges ``[E, 2]`` of a triangle mesh."""
    f = np.asarray(faces, np.int64)
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=0), axis=1)
    return np.unique(e, axis=0)


def fill_unseen(colour_lin, seen, faces, *, regions: dict, kit_lin, mirror=None, number_window=None,
                jersey: str = "jersey", iters: int = DIFFUSE_ITERS):
    """Fill the texels not ``seen`` (see the module docstring). ``colour_lin [V, 3]`` is the pooled linear
    colour (read only where ``seen``), ``regions`` the uniform regions ``{name: bool [V]}``, ``kit_lin
    [V, 3]`` the kit's linear colour per vertex, ``mirror [V]`` from ``mirror_map`` (None: no mirror step),
    ``number_window [V]`` bool texels to fill with the pooled colour of region ``jersey``.

    Returns ``(colour [V, 3] linear, source [V] int8 (FILL_*), counts {name: n})``."""
    c_in = np.asarray(colour_lin, np.float64)
    n = len(c_in)
    seen = np.asarray(seen, bool) & np.isfinite(c_in).all(1)
    lab = region_labels(regions, n)
    win = np.zeros(n, bool) if number_window is None else np.asarray(number_window, bool)
    colour = np.zeros((n, 3))
    source = np.full(n, -1, np.int8)
    use = seen & ~win
    colour[use] = c_in[use]
    source[use] = FILL_SEEN
    # (1) mirror: an unseen texel takes its mirror's pooled colour (same region only)
    if mirror is not None:
        m = np.asarray(mirror, np.int64)
        cand = (source < 0) & ~win & (m >= 0)
        cand[cand] &= (source[m[cand]] == FILL_SEEN) & (lab[m[cand]] == lab[cand])
        colour[cand] = colour[m[cand]]
        source[cand] = FILL_MIRROR
    # the number window: the team's pooled jersey colour (the numbers are per-player decals)
    if win.any():
        jer = (lab == sorted(regions).index(jersey)) if jersey in regions else np.zeros(n, bool)
        pool = jer & (source == FILL_SEEN)
        if pool.any():
            colour[win] = np.median(colour[pool], axis=0)
            source[win] = FILL_NUMBER
    # (2) diffusion within each region: a front from the known texels, then Laplace relaxation of what
    # the front filled, the known texels held fixed
    e = mesh_edges(faces)
    e = e[(lab[e[:, 0]] == lab[e[:, 1]]) & (lab[e[:, 0]] >= 0)]
    src = np.concatenate([e[:, 0], e[:, 1]])
    dst = np.concatenate([e[:, 1], e[:, 0]])
    filled = np.zeros(n, bool)
    while True:
        known = source >= 0
        sel = known[src] & ~known[dst]
        if not sel.any():
            break
        cnt = np.bincount(dst[sel], minlength=n).astype(np.float64)
        acc = np.stack([np.bincount(dst[sel], weights=colour[src[sel], ch], minlength=n) for ch in range(3)], 1)
        new = cnt > 0
        colour[new] = acc[new] / cnt[new, None]
        source[new] = FILL_DIFFUSION
        filled |= new
    if filled.any() and iters > 0:
        deg = np.bincount(dst, minlength=n).astype(np.float64)
        free = filled & (deg > 0)
        for _ in range(int(iters)):
            acc = np.stack([np.bincount(dst, weights=colour[src, ch], minlength=n) for ch in range(3)], 1)
            colour[free] = acc[free] / deg[free, None]
    # (3) the kit's region colour for what no evidence reached
    rest = source < 0
    colour[rest] = np.asarray(kit_lin, np.float64)[rest]
    source[rest] = FILL_KIT
    counts = {FILL_NAMES[k]: int((source == k).sum()) for k in sorted(FILL_NAMES)}
    return colour, source, counts


# ---- files -------------------------------------------------------------------------------------------

def team_path(out_dir, team: str) -> Path:
    if not _TEAM_RE.match(str(team)):
        raise ValueError(f"team {team!r} is not a plain name (letters, digits, - and _)")
    return Path(out_dir) / TEAM_FILE.format(team=team)


def save_team_texture(out_dir, team: str, colour_lin, weight, source, meta: dict) -> Path:
    """Write ``team_<TEAM>.npz``: ``colour [V, 3]`` display-encoded (what mesh_to_gaussians takes),
    ``colour_linear``, ``weight [V]``, ``fill_source [V]`` (FILL_*) and ``meta`` (JSON)."""
    path = team_path(out_dir, team)
    path.parent.mkdir(parents=True, exist_ok=True)
    lin = np.clip(np.asarray(colour_lin, np.float64), 0.0, 1.0)
    atomic_npz(path, colour=linear_to_srgb(lin).astype(np.float32), colour_linear=lin.astype(np.float32),
               weight=np.asarray(weight, np.float32), fill_source=np.asarray(source, np.int8),
               meta=np.asarray(json.dumps(meta, sort_keys=True)))
    return path


def load_team_textures(tex_dir, *, n_vertices: int | None = None) -> dict[str, np.ndarray]:
    """``{team: colour [V, 3] float32, display-encoded}`` from a scripts/05x output directory. Fails loudly
    on a missing directory, a directory with no ``team_*.npz``, or a texture for another mesh."""
    from nfl_gsplat.errors import SetupError

    d = Path(tex_dir)
    fix = f"make it with scripts/05x_team_textures.py --play-dir <play-dir> --masks <MODEL> --out {d}"
    if not d.is_dir():
        raise SetupError(f"team textures: {d} is not a directory; {fix}")
    files = sorted(d.glob("team_*.npz"))
    if not files:
        raise SetupError(f"team textures: no team_<TEAM>.npz in {d}; {fix}")
    out: dict[str, np.ndarray] = {}
    for p in files:
        with np.load(p, allow_pickle=False) as z:
            if "colour" not in z.files:
                raise SetupError(f"{p} has no 'colour' array; re-run scripts/05x_team_textures.py")
            c = np.asarray(z["colour"], np.float32)
        if c.ndim != 2 or c.shape[1] != 3 or not np.isfinite(c).all():
            raise SetupError(f"{p}: colour is {c.shape} (finite [V, 3] expected); re-run scripts/05x_team_textures.py")
        if n_vertices is not None and len(c) != int(n_vertices):
            raise SetupError(f"{p} has {len(c)} texels but the body model has {n_vertices} vertices; "
                             "re-run scripts/05x_team_textures.py with this body model")
        out[p.stem[len("team_"):]] = np.clip(c, 0.0, 1.0)
    return out
