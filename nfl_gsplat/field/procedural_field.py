"""The NFL field drawn from its specification, not reconstructed from footage.

Why
---
Field GEOMETRY and MARKINGS are identical in every NFL stadium and already
encoded exactly in :mod:`nfl_gsplat.calibration.field_landmarks`. Recovering
them from broadcast video is strictly worse than drawing them: the footage is
zoomed, compressed, grazing at distance, occluded by players, and covers only
the part of the field the cameras happened to point at (measured on play_001:
31.8%). Drawn from spec, the markings are exact, sharp at any resolution,
complete, and free.

What this module does NOT cover, because it is venue- and game-specific and can
only come from footage:

  * endzone artwork and midfield logo (``end_zone_rgb`` / ``midfield_rgb``
    give plain-colour stand-ins)
  * turf colour, mowing pattern, wear
  * lighting and shadows (Arizona's retractable roof throws a hard shadow line)

Those composite on top of this as later layers.

Paint is area coverage (:func:`paint_coverage`): every line is a rectangle
with its rule-book edges, scored exactly per texel; numerals and arrows are
sampled finer and box-filtered. The texture is then ``turf * (1 - a) + paint * a``,
so a 4-inch line on a 0.12 m grid is one or two partly painted texels whose
weighted centre is the line's position, never a whole bright texel snapped
to the grid and never a dark fringe.

Output is a metric top-down texture, plus a conversion to a standard 3DGS PLY so
the field is the same primitive as everything else in the scene -- it loads with
:func:`nfl_gsplat.compositing.merge_ply.load_gaussian_ply` and merges with the
player avatars rather than needing a separate renderer.

Frame matches the calibration: X along the field's length, Y across it, Z up,
origin at the centre of the field, playing surface at Z = 0.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from nfl_gsplat.calibration.field_landmarks import (GOAL_LINE_X_M,
                                                    HALF_LENGTH_M,
                                                    HALF_WIDTH_M,
                                                    HASH_OFFSET_M,
                                                    INBOUND_LINE_Y_M,
                                                    NUMBER_BOTTOM_Y_M,
                                                    NUMBER_CENTER_Y_M,
                                                    NUMBER_TOP_Y_M,
                                                    YARD_LINE_SPACING_M,
                                                    YARD_TO_M)
from nfl_gsplat.errors import SetupError
from nfl_gsplat.utils.logging import get_logger

_LOG = get_logger(__name__)

# NFL rule book, in metres. "R1-2-1" is Rule 1, Section 2, Article 1 of the
# NFL Rule Book; "Field Markings" is the notes printed with its field diagram.
# Both are on operations.nfl.com (2024 PDF, page 1 for Rule 1).
_IN = 0.0254
_FT = 0.3048
LINE_WIDTH_M: float = 4.0 * _IN             # Field Markings: all lines 4 in wide...
GOAL_LINE_WIDTH_M: float = 8.0 * _IN        # ...but goal lines 8 in, in the end zone (R1-2-3)
HASH_MARK_LEN_M: float = 24.0 * _IN         # 2 ft (Field Markings, R1-2-2)
HASH_MARK_PITCH_M: float = YARD_TO_M        # one per yard (R1-2-2)
SIDELINE_BORDER_M: float = 6.0 * _FT        # solid white border, at least 6 ft (R1-1-2)
YARD_LINE_GAP_M: float = 8.0 * _IN          # yard lines stop 8 in short of the border (R1-2-1)
YARD_LINE_STUB_M: float = 4.0 * _IN         # ...and continue 4 in beyond it (R1-2-1)
SIDELINE_MARK_GAP_M: float = 8.0 * _IN      # 1-yard marks begin 8 in from the border (R1-2-2)
SIDELINE_MARK_LEN_M: float = 24.0 * _IN     # ...and are 2 ft long (R1-2-2)
TRY_LINE_X_FROM_GOAL_M: float = 2.0 * YARD_TO_M   # 2 yd from the goal line (R1-2-2)
TRY_LINE_LEN_M: float = 1.0 * YARD_TO_M           # 1 yd long (R1-2-2)
# R1-2-1: yard lines are "intersected at right angles by short lines" at the
# inbound lines. The book gives no length; 2 ft, a hash mark's, is assumed.
INBOUND_CROSS_LEN_M: float = 24.0 * _IN
NUMERAL_HEIGHT_M: float = NUMBER_BOTTOM_Y_M - NUMBER_TOP_Y_M   # 6 ft (R1-2-2: "2 yards")
# The NFL book gives no numeral width or spacing. 4 ft is the NCAA/NFHS
# maximum, used as a cap; the gap from the yard line is a plain assumption.
NUMERAL_MAX_WIDTH_M: float = 4.0 * _FT
NUMERAL_GAP_M: float = 1.0 * _FT
_NUMERAL_STROKE = 0.12                      # Hershey stroke, fraction of glyph height
# Field Markings: arrow beside the top of each number but the 50, pointing to the
# goal line; long sides 36 in, crossfield side 18 in, starting 15 in below the
# top of the number and 6 in from the goal-line edge of the outer numeral.
ARROW_SIDE_M: float = 36.0 * _IN
ARROW_BASE_M: float = 18.0 * _IN
ARROW_TOP_DROP_M: float = 15.0 * _IN
ARROW_GAP_M: float = 6.0 * _IN

# Paint is drawn at this pitch or finer, then box-filtered to the texture's.
PAINT_RES_M: float = 0.02
_MIN_SUPERSAMPLE = 4

_TURF_RGB = (58, 122, 62)
_PAINT_RGB = (240, 240, 240)
_MOW_DELTA = 9.0                            # brightness added to alternate 5-yd bands
MIDFIELD_RADIUS_M: float = 5.0 * YARD_TO_M  # placeholder logo disc; not a rule-book size

# SH degree-0 basis constant, the 3DGS convention for turning a colour into the
# DC spherical-harmonic coefficient.
_SH_C0 = 0.28209479177387814


def texture_extent(margin_m: float = SIDELINE_BORDER_M):
    """``(x_min, x_max, y_min, y_max)`` covered by the rendered texture."""
    return (-HALF_LENGTH_M - margin_m, HALF_LENGTH_M + margin_m,
            -HALF_WIDTH_M - margin_m, HALF_WIDTH_M + margin_m)


def _to_px(x_m, y_m, res_m, extent):
    """World metres -> (col, row) in texel-EDGE units: texel ``c`` spans
    ``[c, c + 1)``, so a texel centre is at ``c + 0.5``. Row 0 is +Y, so the
    image reads like a map."""
    x_min, _x_max, _y_min, y_max = extent
    col = (np.asarray(x_m) - x_min) / res_m
    row = (y_max - np.asarray(y_m)) / res_m
    return col, row


def _grid(res_m: float, margin_m: float):
    if res_m <= 0:
        raise SetupError(f"res_m must be positive, got {res_m}")
    extent = texture_extent(margin_m)
    x_min, x_max, y_min, y_max = extent
    width = int(round((x_max - x_min) / res_m))
    height = int(round((y_max - y_min) / res_m))
    if width * height > 200_000_000:
        raise SetupError(
            f"res_m={res_m} would render {width}x{height} px. Pick a coarser "
            "resolution; the markings are vector-exact at any scale, so there "
            "is nothing to gain past the renderer's sampling rate.")
    return extent, height, width


def _supersample(res_m: float) -> int:
    return max(_MIN_SUPERSAMPLE, int(np.ceil(res_m / PAINT_RES_M - 1e-9)))


def _axis_cover(lo: float, hi: float, n: int):
    """Exact fraction of each texel ``[i, i+1)`` inside ``[lo, hi]`` (texel units).

    Returns ``(i0, w)``: ``w[k]`` is the coverage of texel ``i0 + k``."""
    i0 = max(0, int(np.floor(lo)))
    i1 = min(n, int(np.ceil(hi)))
    if i1 <= i0:
        return i0, np.zeros(0, np.float32)
    idx = np.arange(i0, i1, dtype=np.float64)
    w = np.minimum(idx + 1.0, hi) - np.maximum(idx, lo)
    return i0, np.clip(w, 0.0, 1.0).astype(np.float32)


class _Layer:
    """One coverage layer in 0..1 on the texture grid. Shapes union by max.

    Axis-aligned rectangles (every line on the field) get their EXACT area
    coverage, separably; anything else (numerals, arrows, discs) is sampled at
    ``res_m / ss`` in a local window and box-filtered back, which is the same
    thing in the limit. Max is exact where one shape contains the other in a
    texel and undercounts only the few texels where two lines' edges cross.
    """

    def __init__(self, res_m, extent, height, width):
        self.res, self.extent = res_m, extent
        self.cov = np.zeros((height, width), np.float32)
        self.ss = _supersample(res_m)

    def rect(self, x0, x1, y0, y1):
        h, w = self.cov.shape
        c_lo, r_hi = _to_px(x0, y0, self.res, self.extent)
        c_hi, r_lo = _to_px(x1, y1, self.res, self.extent)
        c0, wc = _axis_cover(float(c_lo), float(c_hi), w)
        r0, wr = _axis_cover(float(r_lo), float(r_hi), h)
        if wc.size and wr.size:
            win = self.cov[r0:r0 + wr.size, c0:c0 + wc.size]
            np.maximum(win, np.outer(wr, wc), out=win)

    def window(self, x0, x1, y0, y1):
        """Texel window ``(r0, r1, c0, c1)`` holding a world box, or None."""
        h, w = self.cov.shape
        c_lo, r_hi = _to_px(x0, y0, self.res, self.extent)
        c_hi, r_lo = _to_px(x1, y1, self.res, self.extent)
        c0, c1 = max(0, int(np.floor(c_lo)) - 1), min(w, int(np.ceil(c_hi)) + 1)
        r0, r1 = max(0, int(np.floor(r_lo)) - 1), min(h, int(np.ceil(r_hi)) + 1)
        return None if c1 <= c0 or r1 <= r0 else (r0, r1, c0, c1)

    def fine_to_world(self, win):
        """Affine (2x3) taking a fine-window pixel INDEX (centre-based, as
        OpenCV uses) to world metres; and the window's fine shape."""
        r0, r1, c0, c1 = win
        x_min, _x_max, _y_min, y_max = self.extent
        fp = self.res / self.ss
        # world X = x_min + (c0*ss + j + 0.5) * fp ; Y = y_max - (r0*ss + i + 0.5) * fp
        mat = np.array([[fp, 0.0, x_min + (c0 * self.ss + 0.5) * fp],
                        [0.0, -fp, y_max - (r0 * self.ss + 0.5) * fp]])
        return mat, ((r1 - r0) * self.ss, (c1 - c0) * self.ss)

    def add_fine(self, win, fine):
        """Box-filter a fine-window coverage back to texels and union it in."""
        r0, r1, c0, c1 = win
        down = cv2.resize(fine.astype(np.float32), (c1 - c0, r1 - r0),
                          interpolation=cv2.INTER_AREA)  # exact block mean
        np.maximum(self.cov[r0:r1, c0:c1], down, out=self.cov[r0:r1, c0:c1])

    def fine_centres(self, win):
        mat, (fh, fw) = self.fine_to_world(win)
        jj = np.arange(fw)
        ii = np.arange(fh)
        return (mat[0, 2] + mat[0, 0] * jj)[None, :], (mat[1, 2] + mat[1, 1] * ii)[:, None]

    def convex(self, pts):
        """Filled convex polygon, world metres, either winding."""
        pts = np.asarray(pts, np.float64)
        win = self.window(pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max())
        if win is None:
            return
        xs, ys = self.fine_centres(win)
        area2 = np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1])
        inside = np.ones((ys.shape[0], xs.shape[1]), bool)
        for (ax, ay), (bx, by) in zip(pts, np.roll(pts, -1, axis=0)):
            cross = (bx - ax) * (ys - ay) - (by - ay) * (xs - ax)
            inside &= (cross * np.sign(area2)) >= 0
        self.add_fine(win, inside)

    def disc(self, cx, cy, radius):
        win = self.window(cx - radius, cx + radius, cy - radius, cy + radius)
        if win is None:
            return
        xs, ys = self.fine_centres(win)
        self.add_fine(win, (xs - cx) ** 2 + (ys - cy) ** 2 <= radius ** 2)


def _mow_cover(res_m, extent, width) -> np.ndarray:
    """Per-column fraction of the brighter mown bands, area-exact at the edges."""
    cover = np.zeros(width, np.float32)
    for i in range(-12, 12, 2):
        # Mown bands run across the field every 5 yards. Real, but the pattern
        # and phase are groundskeeper's choice, so this is a plausible default
        # rather than a measurement -- layer 2 replaces it from footage.
        c_lo, _ = _to_px(i * YARD_LINE_SPACING_M, 0, res_m, extent)
        c_hi, _ = _to_px((i + 1) * YARD_LINE_SPACING_M, 0, res_m, extent)
        c0, w = _axis_cover(float(c_lo), float(c_hi), width)
        cover[c0:c0 + w.size] += w
    return np.clip(cover, 0.0, 1.0)


def paint_coverage(res_m: float, *, numbers: bool = True,
                   margin_m: float = SIDELINE_BORDER_M,
                   rulebook_marks: bool = False) -> np.ndarray:
    """Fraction of each texel covered by white paint: ``float32 [H, W]`` in 0..1.

    The grid is :func:`render_field_texture`'s. Lines are exact rectangles with
    their metric edges, so a 4-inch line on a 0.12 m grid is a column of about
    0.85 coverage (or two partial ones), never a whole-texel stroke, and its
    coverage-weighted centre sits on its metric position.

    ``rulebook_marks`` swaps the simple layout (4-inch boundary lines centred on
    the boundary, yard lines to the sidelines) for the NFL Rule Book's: the 6 ft
    solid border outside the field, 8-inch goal lines in the end zones, yard
    lines stopping 8 in short of the border, the 1-yard marks by the sidelines,
    the inbound cross lines, the try lines and the numeral arrows.
    """
    extent, height, width = _grid(res_m, margin_m)
    layer = _Layer(res_m, extent, height, width)
    lw = LINE_WIDTH_M
    half_lw = lw / 2

    # Yard lines every 5 yards between the goal lines.
    n_lines = int(round(2 * GOAL_LINE_X_M / YARD_LINE_SPACING_M))
    yard_xs = [-GOAL_LINE_X_M + i * YARD_LINE_SPACING_M for i in range(n_lines + 1)]

    if not rulebook_marks:
        for x in yard_xs:
            layer.rect(x - half_lw, x + half_lw, -HALF_WIDTH_M, HALF_WIDTH_M)
        # Sidelines and end lines, centred on the boundary, closed at the corners.
        for sy in (-1.0, 1.0):
            y = sy * HALF_WIDTH_M
            layer.rect(-HALF_LENGTH_M - half_lw, HALF_LENGTH_M + half_lw, y - half_lw, y + half_lw)
        for sx in (-1.0, 1.0):
            x = sx * HALF_LENGTH_M
            layer.rect(x - half_lw, x + half_lw, -HALF_WIDTH_M - half_lw, HALF_WIDTH_M + half_lw)
    else:
        border = SIDELINE_BORDER_M
        outer_x, outer_y = HALF_LENGTH_M + border, HALF_WIDTH_M + border
        # R1-1-2: the border is out of bounds; the field is measured to its
        # inside edge. Sidelines run the full length, end lines the full width.
        for sy in (-1.0, 1.0):
            layer.rect(-outer_x, outer_x, *sorted((sy * HALF_WIDTH_M, sy * outer_y)))
        for sx in (-1.0, 1.0):
            layer.rect(*sorted((sx * HALF_LENGTH_M, sx * outer_x)), -outer_y, outer_y)
        # R1-2-3: the goal line's field-side edge IS the goal line; its 8 in lie
        # in the end zone. R1-2-2: goal lines are continuous, so border to border.
        for sx in (-1.0, 1.0):
            layer.rect(*sorted((sx * GOAL_LINE_X_M, sx * (GOAL_LINE_X_M + GOAL_LINE_WIDTH_M))),
                       -HALF_WIDTH_M, HALF_WIDTH_M)
        y_end = HALF_WIDTH_M - YARD_LINE_GAP_M
        for x in yard_xs[1:-1]:
            layer.rect(x - half_lw, x + half_lw, -y_end, y_end)
            for sy in (-1.0, 1.0):
                # R1-2-1: a 4 in stub past the border's outer edge (visible only
                # with margin_m > 6 ft 4 in).
                layer.rect(x - half_lw, x + half_lw,
                           *sorted((sy * outer_y, sy * (outer_y + YARD_LINE_STUB_M))))
                # R1-2-1: inbound cross line, its inbound edge on the inbound line.
                yc = sy * (INBOUND_LINE_Y_M + half_lw)
                layer.rect(x - INBOUND_CROSS_LEN_M / 2, x + INBOUND_CROSS_LEN_M / 2,
                           yc - half_lw, yc + half_lw)
        # R1-2-2: 1-yard marks 8 in inside the border, 2 ft long, between the
        # 5-yard lines.
        n_yd = int(round(GOAL_LINE_X_M / YARD_TO_M))
        y_in, y_out = HALF_WIDTH_M - SIDELINE_MARK_GAP_M - SIDELINE_MARK_LEN_M, \
            HALF_WIDTH_M - SIDELINE_MARK_GAP_M
        for k in range(-n_yd + 1, n_yd):
            if k % 5 == 0:
                continue
            x = k * YARD_TO_M
            layer.rect(x - half_lw, x + half_lw, y_in, y_out)
            layer.rect(x - half_lw, x + half_lw, -y_out, -y_in)
        # R1-2-2: try lines, 1 yd long, 2 yd out from the middle of each goal line.
        for sx in (-1.0, 1.0):
            x = sx * (GOAL_LINE_X_M - TRY_LINE_X_FROM_GOAL_M)
            layer.rect(x - half_lw, x + half_lw, -TRY_LINE_LEN_M / 2, TRY_LINE_LEN_M / 2)

    # Hash marks: one per YARD, 2 ft long, on both hash rows. These are the
    # cross-field constraint the endzone calibration depends on, so they must
    # sit exactly at +-HASH_OFFSET_M. (Under the rule book the 5-yard lines
    # carry cross lines instead, so the ticks there are skipped.)
    n_hash = int(round(GOAL_LINE_X_M / HASH_MARK_PITCH_M))
    for k in range(-n_hash + 1, n_hash):
        if rulebook_marks and k % 5 == 0:
            continue
        x = k * HASH_MARK_PITCH_M
        for sign in (-1.0, 1.0):
            y = sign * HASH_OFFSET_M
            layer.rect(x - half_lw, x + half_lw, y - HASH_MARK_LEN_M / 2, y + HASH_MARK_LEN_M / 2)

    if numbers:
        _draw_numbers(layer, arrows=rulebook_marks)
    return layer.cov


def render_field_texture(res_m: float = 0.05, *, turf_rgb=_TURF_RGB,
                         paint_rgb=_PAINT_RGB, mow_stripes: bool = True,
                         numbers: bool = True,
                         margin_m: float = SIDELINE_BORDER_M,
                         rulebook_marks: bool = False,
                         end_zone_rgb=None, midfield_rgb=None,
                         midfield_radius_m: float = MIDFIELD_RADIUS_M) -> np.ndarray:
    """Top-down BGR texture of the regulation markings.

    ``res_m`` is metres per pixel. Returns ``uint8`` ``[H, W, 3]`` spanning
    :func:`texture_extent`. Colours are RGB. Paint is composited by its exact
    coverage (:func:`paint_coverage`), ``turf * (1 - a) + paint * a``, so edges
    are partial texels of the right weight and never darker than the turf.

    ``end_zone_rgb`` fills each end zone (end line to goal line, sideline to
    sideline) and ``midfield_rgb`` a disc of ``midfield_radius_m`` at the 50,
    as plain stand-ins for venue artwork; None (the default) leaves turf.
    ``rulebook_marks``: see :func:`paint_coverage`.
    """
    extent, height, width = _grid(res_m, margin_m)

    base = np.empty((height, width, 3), np.float32)
    base[:] = np.asarray(turf_rgb, np.float32)[::-1]          # cv2 is BGR
    if mow_stripes:
        base += _MOW_DELTA * _mow_cover(res_m, extent, width)[None, :, None]
        np.clip(base, 0.0, 255.0, out=base)

    def _fill(cov, rgb):
        a = cov[..., None]
        base[:] = base * (1.0 - a) + np.asarray(rgb, np.float32)[::-1] * a

    if end_zone_rgb is not None:
        zone = _Layer(res_m, extent, height, width)
        for sx in (-1.0, 1.0):
            zone.rect(*sorted((sx * GOAL_LINE_X_M, sx * HALF_LENGTH_M)), -HALF_WIDTH_M, HALF_WIDTH_M)
        _fill(zone.cov, end_zone_rgb)
    if midfield_rgb is not None:
        if midfield_radius_m <= 0:
            raise SetupError(f"midfield_radius_m must be positive, got {midfield_radius_m}")
        disc = _Layer(res_m, extent, height, width)
        disc.disc(0.0, 0.0, midfield_radius_m)
        _fill(disc.cov, midfield_rgb)

    _fill(paint_coverage(res_m, numbers=numbers, margin_m=margin_m,
                         rulebook_marks=rulebook_marks), paint_rgb)
    return np.clip(np.rint(base), 0, 255).astype(np.uint8)


def _glyph(digit: str, ink_px: float):
    """A digit's coverage (float32, 0..1) cropped to its ink box (>= 0.5), with
    the Hershey glyph scaled so the ink is about ``ink_px`` tall."""
    font = cv2.FONT_HERSHEY_DUPLEX
    (_w, h1), _b = cv2.getTextSize(digit, font, 1.0, 1)
    scale = ink_px / h1
    thick = max(1, int(round(_NUMERAL_STROKE * ink_px)))
    (tw, th), base = cv2.getTextSize(digit, font, scale, thick)
    pad = thick + 4
    canvas = np.zeros((th + base + 2 * pad, tw + 2 * pad), np.uint8)
    cv2.putText(canvas, digit, (pad, pad + th), font, scale, 255, thick, cv2.LINE_AA)
    rows, cols = np.nonzero(canvas >= 128)
    return canvas.astype(np.float32) / 255.0, (cols.min(), cols.max() + 1, rows.min(), rows.max() + 1)


def _draw_numbers(layer: _Layer, *, arrows: bool):
    """Yard numerals at both number rows, as coverage.

    Glyph shapes are approximated with a stroked OpenCV font; NFL numerals are a
    specific typeface. Height, position and orientation follow the rule book,
    which is what calibration and geometry care about -- swap in real glyphs
    later if photoreal close-ups need them.

    Each digit's ink box is mapped exactly onto its metric box: 6 ft from
    NUMBER_TOP_Y_M to NUMBER_BOTTOM_Y_M, at most NUMERAL_MAX_WIDTH_M wide, inner
    edge NUMERAL_GAP_M from the yard line. Numerals face the nearer sideline
    (bottoms 12 yd in, R1-2-2), so the -Y row reads upright on this map (row 0
    is +Y) and the +Y row is the same label turned 180 degrees.
    """
    fine_pitch = layer.res / layer.ss
    glyphs = {}
    for i in range(1, 20):
        x = -GOAL_LINE_X_M + i * YARD_LINE_SPACING_M
        yards = int(round((GOAL_LINE_X_M - abs(x)) / YARD_TO_M))
        if yards % 10 or yards == 0:
            continue
        label = f"{yards}"
        for row_sign in (-1.0, 1.0):
            # Label frame: u along the reading direction, v toward the TOP of the
            # numeral (midfield). Upright (-Y row): u = +X, v = +Y.
            u_dir, v_dir = (1.0, 1.0) if row_sign < 0 else (-1.0, -1.0)
            y_mid = row_sign * NUMBER_CENTER_Y_M
            boxes = []
            for k, d in enumerate(label):
                if d not in glyphs:
                    glyphs[d] = _glyph(d, NUMERAL_HEIGHT_M / fine_pitch)
                src, (s_c0, s_c1, s_r0, s_r1) = glyphs[d]
                sy = NUMERAL_HEIGHT_M / (s_r1 - s_r0)                  # metres per src px
                sx = min(sy, NUMERAL_MAX_WIDTH_M / (s_c1 - s_c0))
                w_m = sx * (s_c1 - s_c0)
                # Digit box along u: first digit left of the line, second right.
                u0 = -NUMERAL_GAP_M - w_m if k == 0 else NUMERAL_GAP_M
                # src edge coords (a, b) -> label (u, v) -> world (X, Y).
                #   u = u0 + sx (a - s_c0);  v = H/2 - sy (b - s_r0)
                #   X = x + u_dir u;          Y = y_mid + v_dir v
                to_world = np.array([
                    [u_dir * sx, 0.0, x + u_dir * (u0 - sx * s_c0)],
                    [0.0, -v_dir * sy, y_mid + v_dir * (NUMERAL_HEIGHT_M / 2 + sy * s_r0)]])
                xs = sorted((x + u_dir * u0, x + u_dir * (u0 + w_m)))
                ys = sorted((y_mid - NUMERAL_HEIGHT_M / 2, y_mid + NUMERAL_HEIGHT_M / 2))
                boxes.append((xs, ys))
                win = layer.window(xs[0], xs[1], ys[0], ys[1])
                if win is None:
                    continue
                fine_to_world, (fh, fw) = layer.fine_to_world(win)
                # src INDEX -> world: edge = index + 0.5.
                src_to_world = to_world.copy()
                src_to_world[:, 2] += to_world[:, :2] @ np.array([0.5, 0.5])
                # world -> fine INDEX (fine_to_world is diagonal).
                inv = np.array([[1.0 / fine_to_world[0, 0], 0.0, -fine_to_world[0, 2] / fine_to_world[0, 0]],
                                [0.0, 1.0 / fine_to_world[1, 1], -fine_to_world[1, 2] / fine_to_world[1, 1]]])
                mat = inv[:, :2] @ src_to_world[:, :2]
                off = inv[:, :2] @ src_to_world[:, 2] + inv[:, 2]
                fine = cv2.warpAffine(src, np.hstack([mat, off[:, None]]), (fw, fh),
                                      flags=cv2.INTER_LINEAR, borderValue=0.0)
                layer.add_fine(win, fine)
            if arrows and yards != 50:
                _draw_arrow(layer, x, row_sign, boxes)


def _draw_arrow(layer: _Layer, x: float, row_sign: float, boxes):
    """The triangle beside the outer numeral, pointing at the nearer goal line."""
    goal = 1.0 if x > 0 else -1.0
    edge = max(b[0][1] for b in boxes) if goal > 0 else min(b[0][0] for b in boxes)
    base_x = edge + goal * ARROW_GAP_M
    tip_x = base_x + goal * np.sqrt(ARROW_SIDE_M ** 2 - (ARROW_BASE_M / 2) ** 2)
    # "Below the top" = from the numeral's top (midfield side) toward its bottom.
    top = row_sign * NUMBER_TOP_Y_M
    y0 = top + row_sign * ARROW_TOP_DROP_M
    y1 = y0 + row_sign * ARROW_BASE_M
    layer.convex([(base_x, y0), (base_x, y1), (tip_x, 0.5 * (y0 + y1))])


def texture_to_gaussians(texture: np.ndarray, res_m: float, *,
                         margin_m: float = SIDELINE_BORDER_M,
                         opacity: float = 0.99,
                         thickness_ratio: float = 0.05):
    """Flat, opaque, view-independent gaussians -- one per texel.

    A plane needs no volumetric model, so each texel becomes a disc lying IN the
    surface: two in-plane axes about a texel wide, the third almost zero.
    Spherical harmonics stop at degree 0 because turf and paint are effectively
    Lambertian; that also keeps the file small enough to merge with player
    avatars without special handling.

    Returns the arrays a 3DGS PLY needs, in the storage conventions the format
    uses: scale as log(sigma), opacity as logit(alpha), colour as the DC SH
    coefficient.
    """
    height, width = texture.shape[:2]
    extent = texture_extent(margin_m)
    x_min, _x_max, _y_min, y_max = extent

    cols = np.arange(width) + 0.5
    rows = np.arange(height) + 0.5
    grid_x = x_min + cols * res_m
    grid_y = y_max - rows * res_m
    mesh_x, mesh_y = np.meshgrid(grid_x, grid_y)
    xyz = np.stack([mesh_x.ravel(), mesh_y.ravel(),
                    np.zeros(mesh_x.size)], axis=1).astype(np.float32)

    rgb = texture.reshape(-1, 3)[:, ::-1].astype(np.float32) / 255.0   # BGR->RGB
    f_dc = ((rgb - 0.5) / _SH_C0).astype(np.float32)

    # sigma = half a texel leaves gaps: with opacity 0.99 the summed opacity is
    # 0.89 midway between two texel centres and 0.85 at a texel corner, so 11-16%
    # of whatever lies behind shows through as a lattice up close (0.7 texel gives
    # 0.99 / 0.986, at the cost of a wider blur). A plane is better drawn as a
    # texture than as splats; see the render notes (F2).
    sigma_xy = 0.5 * res_m
    sigma_z = max(thickness_ratio * res_m, 1e-4)
    scale = np.tile(np.log([sigma_xy, sigma_xy, sigma_z]).astype(np.float32),
                    (len(xyz), 1))

    alpha = float(np.clip(opacity, 1e-4, 1 - 1e-4))
    opac = np.full(len(xyz), np.log(alpha / (1 - alpha)), np.float32)

    rot = np.tile(np.array([1.0, 0.0, 0.0, 0.0], np.float32), (len(xyz), 1))
    return xyz, rot, scale, opac, f_dc


def write_field_gaussian_ply(path: Path | str, res_m: float = 0.05,
                             **render_kwargs) -> Path:
    """Render the markings and write them as a standard 3DGS PLY.

    Degree-0 SH, so the properties are x/y/z, rot_0..3, scale_0..2, opacity and
    f_dc_0..2 -- every value float32, which is what
    :func:`~nfl_gsplat.compositing.merge_ply.load_gaussian_ply` requires and
    what common splat viewers accept.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    margin = render_kwargs.get("margin_m", SIDELINE_BORDER_M)
    texture = render_field_texture(res_m, **render_kwargs)
    xyz, rot, scale, opac, f_dc = texture_to_gaussians(texture, res_m,
                                                       margin_m=margin)

    names = (["x", "y", "z"]
             + [f"rot_{i}" for i in range(4)]
             + [f"scale_{i}" for i in range(3)]
             + ["opacity"]
             + [f"f_dc_{i}" for i in range(3)])
    header = ("ply\nformat binary_little_endian 1.0\n"
              f"element vertex {len(xyz)}\n"
              + "".join(f"property float {n}\n" for n in names)
              + "end_header\n").encode("ascii")

    table = np.concatenate(
        [xyz, rot, scale, opac[:, None], f_dc], axis=1).astype(np.float32)
    with open(path, "wb") as handle:
        handle.write(header)
        handle.write(table.tobytes())

    _LOG.info("procedural field: %d gaussians at %.3f m/px -> %s (%.1f MB)",
              len(xyz), res_m, path, path.stat().st_size / 1e6)
    return path
