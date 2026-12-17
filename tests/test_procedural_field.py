"""Tests for the spec-drawn field.

These check METRIC correctness, not looks. The markings double as the geometric
reference the calibration is validated against, so a yard line in the wrong
place is a silent error that would propagate into every pose downstream.
"""
from __future__ import annotations

import numpy as np
import pytest

from nfl_gsplat.calibration.field_landmarks import (GOAL_LINE_X_M,
                                                    HALF_LENGTH_M,
                                                    HALF_WIDTH_M,
                                                    HASH_OFFSET_M,
                                                    YARD_LINE_SPACING_M)
from nfl_gsplat.compositing.merge_ply import load_gaussian_ply
from nfl_gsplat.errors import SetupError
from nfl_gsplat.field.procedural_field import (HASH_MARK_PITCH_M,
                                               render_field_texture,
                                               texture_extent,
                                               texture_to_gaussians,
                                               write_field_gaussian_ply)

RES = 0.04


def _sample(img, x_m, y_m, res_m=RES):
    """Brightest pixel within a paint-width of a world point."""
    x_min, _x_max, _y_min, y_max = texture_extent()
    col = int(round((x_m - x_min) / res_m))
    row = int(round((y_max - y_m) / res_m))
    patch = img[max(0, row - 2):row + 3, max(0, col - 2):col + 3]
    return int(patch.max()) if patch.size else 0


def test_yard_lines_sit_at_their_metric_positions():
    img = render_field_texture(RES, numbers=False)
    for i in range(int(2 * GOAL_LINE_X_M / YARD_LINE_SPACING_M) + 1):
        x = -GOAL_LINE_X_M + i * YARD_LINE_SPACING_M
        assert _sample(img, x, 0.0) > 200, f"no paint on the yard line at x={x:.3f}"


def test_between_yard_lines_is_turf():
    """If everything reads as paint the position test proves nothing."""
    img = render_field_texture(RES, numbers=False)
    x = -GOAL_LINE_X_M + 0.5 * YARD_LINE_SPACING_M
    assert _sample(img, x, 0.0) < 200, "midway between yard lines is painted"


def test_hash_rows_are_at_the_calibration_offset():
    """The endzone calibration takes its cross-field constraint from these."""
    img = render_field_texture(RES, numbers=False)
    # Hash marks sit every YARD, so sample at one that is not also a yard line
    # (x=0 is the 50 and is painted full width, which would pass for the wrong
    # reason). One yard off the 50 is a hash mark and nothing else.
    x_hash = HASH_MARK_PITCH_M
    for sign in (-1.0, 1.0):
        assert _sample(img, x_hash, sign * HASH_OFFSET_M) > 200, "hash row missing"
    assert _sample(img, x_hash, 1.5 * HASH_OFFSET_M) < 200, "hash rows are not localised"


def test_sidelines_and_end_lines_bound_the_field():
    img = render_field_texture(RES, numbers=False)
    assert _sample(img, 0.0, HALF_WIDTH_M) > 200
    assert _sample(img, 0.0, -HALF_WIDTH_M) > 200
    assert _sample(img, HALF_LENGTH_M, 0.0) > 200
    assert _sample(img, -HALF_LENGTH_M, 0.0) > 200


def test_gaussians_are_flat_and_lie_in_the_surface():
    """A plane needs no volume; discs in the surface, not blobs above it."""
    img = render_field_texture(0.2, numbers=False)
    xyz, rot, scale, opac, f_dc = texture_to_gaussians(img, 0.2)
    assert np.allclose(xyz[:, 2], 0.0)
    sigma = np.exp(scale)
    assert (sigma[:, 2] < sigma[:, 0] / 5).all(), "gaussians are not flattened"
    assert np.allclose(rot, np.array([1.0, 0.0, 0.0, 0.0])), "expected identity rotation"
    assert np.isfinite(f_dc).all() and np.isfinite(opac).all()


def test_ply_round_trips_through_the_repo_loader(tmp_path):
    """The field must be the SAME primitive as the players.

    render_gsplat merges the field batch with the avatar batches, so if this
    file does not load with the project's own reader the whole compositing path
    needs a special case.
    """
    out = write_field_gaussian_ply(tmp_path / "field.ply", 0.3, numbers=False)
    batch = load_gaussian_ply(out)
    batch.assert_no_nans()
    assert batch.sh_degree == 0
    assert batch.num_gaussians > 1000
    assert np.abs(batch.xyz[:, 0]).max() >= HALF_LENGTH_M
    assert np.allclose(batch.xyz[:, 2], 0.0)


def test_colour_survives_the_sh_encoding(tmp_path):
    """f_dc is a spherical-harmonic coefficient, not a colour.

    Getting the C0 factor wrong yields a field that loads fine and renders the
    wrong brightness, which is exactly the kind of error that survives review.
    """
    # Paint is area coverage now: a 4-inch line fills a third of a 0.3 m texel,
    # so no line texel is paint-white. The rule book's 6 ft solid border is.
    out = write_field_gaussian_ply(tmp_path / "field.ply", 0.3, numbers=False,
                                   rulebook_marks=True)
    batch = load_gaussian_ply(out)
    rgb = 0.5 + 0.28209479177387814 * batch.sh[:, :, 0]
    assert rgb.min() > -0.05 and rgb.max() < 1.05, "decoded colour out of range"
    green = rgb[:, 1]
    assert green.max() > 0.8, "no bright paint decoded"
    assert np.median(green) < 0.7, "everything decoded as paint"


def test_absurd_resolution_fails_loud():
    with pytest.raises(SetupError, match="coarser"):
        render_field_texture(0.0005)


# --- paint as coverage (sharp, exact, no halo) --------------------------------

from nfl_gsplat.calibration.field_landmarks import (NUMBER_BOTTOM_Y_M,  # noqa: E402
                                                    NUMBER_TOP_Y_M,
                                                    YARD_TO_M)
from nfl_gsplat.field.procedural_field import (GOAL_LINE_WIDTH_M,  # noqa: E402
                                               HASH_MARK_LEN_M, LINE_WIDTH_M,
                                               NUMERAL_MAX_WIDTH_M,
                                               SIDELINE_BORDER_M,
                                               TRY_LINE_LEN_M, paint_coverage)


def _col_x(res, n):
    x_min = texture_extent()[0]
    return x_min + (np.arange(n) + 0.5) * res


def _row_y(res, n):
    y_max = texture_extent()[3]
    return y_max - (np.arange(n) + 0.5) * res


def _row_of(y, res):
    return int((texture_extent()[3] - y) / res)


def _col_of(x, res):
    return int((x - texture_extent()[0]) / res)


def _line_profile(cov, res, x, y, half_window_m=0.5):
    """Coverage along X through the row holding ``y``, within a window of ``x``."""
    row = _row_of(y, res)
    xs = _col_x(res, cov.shape[1])
    sel = np.abs(xs - x) < half_window_m
    return xs[sel], cov[row, sel]


@pytest.mark.parametrize("res", [0.12, 0.05])
def test_lines_are_exact_coverage_at_their_metric_positions(res):
    """A 4-inch line is a column of ~LINE_WIDTH/res coverage, not a whole-texel
    stroke, and its coverage-weighted centre is on its metric position."""
    cov = paint_coverage(res, numbers=False)
    width_texels = LINE_WIDTH_M / res
    xs_yard = [-GOAL_LINE_X_M + i * YARD_LINE_SPACING_M
               for i in range(int(round(2 * GOAL_LINE_X_M / YARD_LINE_SPACING_M)) + 1)]
    xs_hash = [k * YARD_TO_M for k in range(-49, 50) if k % 5]
    for x, y in [(x, -5.0) for x in xs_yard] + [(x, HASH_OFFSET_M) for x in xs_hash] \
            + [(x, -HASH_OFFSET_M) for x in xs_hash]:
        xs, prof = _line_profile(cov, res, x, y)
        assert prof.max() <= min(1.0, width_texels) + 1e-5, f"line at x={x:.3f} is fatter than 4 in"
        assert abs(prof.sum() - width_texels) < 1e-4, f"line at x={x:.3f} has the wrong area"
        centre = (prof * xs).sum() / prof.sum()
        assert abs(centre - x) <= 0.01, f"line at x={x:.3f} centred at {centre:.4f}"


def test_hash_marks_are_two_feet_long_and_centred_on_the_hash_row():
    res = 0.05
    cov = paint_coverage(res, numbers=False)
    ys = _row_y(res, cov.shape[0])
    x = 3 * YARD_TO_M
    c0, c1 = _col_of(x - 0.3, res), _col_of(x + 0.3, res)
    for sign in (-1.0, 1.0):
        sel = np.abs(ys - sign * HASH_OFFSET_M) < 1.0
        patch = cov[sel, c0:c1]
        area = patch.sum() * res * res
        assert area == pytest.approx(LINE_WIDTH_M * HASH_MARK_LEN_M, rel=1e-4)
        centre = (patch.sum(axis=1) * ys[sel]).sum() / patch.sum()
        assert abs(centre - sign * HASH_OFFSET_M) < 1e-3


def test_paint_coverage_is_a_fraction_zero_on_turf_and_full_on_lines():
    res = 0.02
    cov = paint_coverage(res)
    assert cov.dtype == np.float32
    assert cov.min() >= 0.0 and cov.max() <= 1.0
    # Open turf: between two yard lines, well clear of hashes and numerals.
    x = -GOAL_LINE_X_M + 2.5 * YARD_LINE_SPACING_M
    assert cov[_row_of(7.0, res), _col_of(x, res)] == 0.0
    assert cov[_row_of(-20.0, res), _col_of(x, res)] == 0.0
    # A 4-inch line holds whole fine texels at 0.02 m.
    _xs, prof = _line_profile(cov, res, 0.0, -5.0)
    assert prof.max() > 0.999


@pytest.mark.parametrize("res", [0.12, 0.05])
def test_numeral_edges_are_never_darker_than_the_turf(res):
    """Main drew numerals with LINE_AA on black and copied where non-zero, so
    every edge texel was paint x coverage over BLACK: a dark halo."""
    with_numbers = render_field_texture(res).astype(int)
    without = render_field_texture(res, numbers=False).astype(int)
    changed = (with_numbers != without).any(axis=2)
    assert changed.sum() > 100, "no numerals drawn"
    assert (with_numbers[changed] >= without[changed]).all(), "numeral edge darker than turf"


def test_numerals_fill_their_rule_book_box():
    """6 ft tall between NUMBER_TOP_Y_M and NUMBER_BOTTOM_Y_M; no digit wider
    than 4 ft."""
    res = 0.03
    cov = paint_coverage(res) - paint_coverage(res, numbers=False)
    ys = _row_y(res, cov.shape[0])
    xs = _col_x(res, cov.shape[1])
    x = GOAL_LINE_X_M - 10 * YARD_TO_M                    # the home 10
    near = np.abs(xs - x) < 3.0
    for sign in (-1.0, 1.0):
        rows = np.nonzero((cov[:, near] > 0.5).any(axis=1) & (np.sign(ys) == sign))[0]
        lo, hi = sorted((sign * NUMBER_TOP_Y_M, sign * NUMBER_BOTTOM_Y_M))
        assert ys[rows].min() == pytest.approx(lo, abs=1.5 * res)
        assert ys[rows].max() == pytest.approx(hi, abs=1.5 * res)
        ink = (cov[rows][:, near] > 0.5).any(axis=0)
        for side in (xs[near] < x, xs[near] > x):
            cols = np.nonzero(ink & side)[0]
            assert cols.size and (cols.max() - cols.min() + 1) * res <= NUMERAL_MAX_WIDTH_M + 2 * res


def test_numerals_face_the_nearer_sideline():
    """The -Y row reads upright on the map (row 0 is +Y); the +Y row is turned
    180 degrees, so the two rows are point reflections of each other."""
    res = 0.03
    cov = paint_coverage(res) - paint_coverage(res, numbers=False)
    x = -GOAL_LINE_X_M + 4 * YARD_LINE_SPACING_M          # the away 20: x = -27.432
    c0, c1 = _col_of(x - 3.0, res), _col_of(x + 3.0, res)
    lower = cov[_row_of(-11.0, res):_row_of(-14.0, res), c0:c1]
    upper = cov[_row_of(14.0, res):_row_of(11.0, res), c0:c1]
    # Point reflection about the centre line: compare upper to lower rotated.
    assert np.abs(upper - np.rot90(lower, 2)).mean() < 0.02
    # Upright "20" on the -Y row: the "2" has its flat base at the bottom
    # (nearer the -Y sideline), so the left digit's bottom rows hold more ink.
    left = lower[:, : lower.shape[1] // 2]
    rows = np.nonzero(left.sum(axis=1) > 0)[0]
    top_rows, bottom_rows = rows[: len(rows) // 4], rows[-len(rows) // 4:]
    assert left[bottom_rows].sum() > left[top_rows].sum()


def test_plain_end_zones_and_midfield_only_when_asked():
    res = 0.1
    default = render_field_texture(res)
    blue, red = (10, 20, 200), (200, 30, 30)
    filled = render_field_texture(res, end_zone_rgb=blue, midfield_rgb=red,
                                  midfield_radius_m=3.0)
    ez = (_row_of(0.0, res), _col_of(50.0, res))
    mid = (_row_of(1.0, res), _col_of(1.5, res))
    assert tuple(filled[ez]) == blue[::-1]
    assert tuple(filled[mid]) == red[::-1]
    for px in (ez, mid):
        assert tuple(default[px]) not in (blue[::-1], red[::-1])
    outside = (_row_of(8.0, res), _col_of(1.5, res))
    assert (filled[outside] == default[outside]).all()
    # Only the fills change: the paint still sits on top of them.
    goal = (_row_of(-5.0, res), _col_of(GOAL_LINE_X_M, res))
    assert filled[goal].min() > 150
    with pytest.raises(SetupError):
        render_field_texture(res, midfield_rgb=red, midfield_radius_m=0.0)


def test_rulebook_marks_default_off():
    assert np.array_equal(render_field_texture(0.1), render_field_texture(0.1, rulebook_marks=False))
    assert np.array_equal(paint_coverage(0.1), paint_coverage(0.1, rulebook_marks=False))


def test_rulebook_marks_follow_the_book():
    res = 0.02
    cov = paint_coverage(res, rulebook_marks=True)
    # Solid 6 ft border outside the sidelines and end lines.
    assert cov[_row_of(HALF_WIDTH_M + SIDELINE_BORDER_M / 2, res), _col_of(10.0, res)] == 1.0
    assert cov[_row_of(0.0, res), _col_of(HALF_LENGTH_M + SIDELINE_BORDER_M / 2, res)] == 1.0
    # Goal line: 8 in wide, its field-side edge on GOAL_LINE_X_M, in the end zone.
    xs, prof = _line_profile(cov, res, GOAL_LINE_X_M + 0.1, -5.0)
    assert prof.sum() * res == pytest.approx(GOAL_LINE_WIDTH_M, rel=1e-3)
    centre = (prof * xs).sum() / prof.sum()
    assert centre == pytest.approx(GOAL_LINE_X_M + GOAL_LINE_WIDTH_M / 2, abs=0.005)
    # Yard lines stop 8 in short of the border.
    x10 = _col_of(-GOAL_LINE_X_M + 2 * YARD_LINE_SPACING_M, res)
    assert cov[_row_of(HALF_WIDTH_M - 0.1, res), x10 - 2:x10 + 3].max() == 0.0
    assert cov[_row_of(HALF_WIDTH_M - 0.3, res), x10 - 2:x10 + 3].max() == 1.0
    # 1-yard marks by the sideline, and the try lines.
    assert cov[_row_of(HALF_WIDTH_M - 0.5, res), _col_of(YARD_TO_M, res)] > 0.9
    try_x = GOAL_LINE_X_M - 2 * YARD_TO_M
    assert cov[_row_of(0.0, res), _col_of(try_x, res)] > 0.9
    assert cov[_row_of(TRY_LINE_LEN_M / 2 + 0.1, res), _col_of(try_x, res)] == 0.0
    # Arrows beside every numeral but the 50, toward the nearer goal line.
    plain = paint_coverage(res)
    for x, has_arrow in [(GOAL_LINE_X_M - 10 * YARD_TO_M, True),
                         (-(GOAL_LINE_X_M - 20 * YARD_TO_M), True), (0.0, False)]:
        goal = np.sign(x) if x else 1.0
        row = _row_of(-(NUMBER_TOP_Y_M + 0.6), res)
        c0, c1 = sorted((_col_of(x + goal * 1.4, res), _col_of(x + goal * 4.0, res)))
        extra = cov[row, c0:c1] - plain[row, c0:c1]
        assert (extra.max() > 0.9) == has_arrow, f"arrow at x={x:.2f}"


def test_yard_numerals_blend_into_the_turf_without_a_dark_edge():
    """Every numeral pixel is the turf under it moved toward the paint: the
    anti-aliased edge was pasted as paint-over-black, a dark halo round each."""
    from nfl_gsplat.field.procedural_field import render_field_texture

    plain = render_field_texture(0.12, numbers=False, mow_stripes=False).astype(int)
    img = render_field_texture(0.12, numbers=True, mow_stripes=False).astype(int)
    changed = np.any(img != plain, axis=2)
    assert changed.sum() > 1000                                   # the numerals are there
    turf, new = plain[changed], img[changed]
    assert np.all(new >= turf - 1), int((turf - new).max())      # the paint is lighter than turf in every channel
