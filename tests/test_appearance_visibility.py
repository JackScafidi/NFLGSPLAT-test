"""Footage colour must come only from pixels where the body is the nearest surface and the film gives
the pixel to that player (render review N1); the default stays the facing-only sampling."""
import numpy as np

from nfl_gsplat.compositing import appearance as ap
from nfl_gsplat.compositing.appearance import project, vertex_colours_from_view

def _two_players():
    """Player A (red front, white back) with player B (blue) standing in front of half of him."""
    from tests._meshes import cam as mcam, ellipsoid, film

    w, h = 320, 240
    K, R, t = mcam([0.0, -10.0, 1.0], f=600.0, w=w, h=h)
    a = ellipsoid(radii=(0.25, 0.15, 0.9), centre=(0.0, 0.0, 0.9))
    b = ellipsoid(radii=(0.25, 0.15, 0.9), centre=(0.25, -1.0, 0.9))      # 1 m nearer, half across A
    col_a = np.where((a[0][:, 1] < 0)[:, None], [[1.0, 0.0, 0.0]], [[1.0, 1.0, 1.0]])
    col_b = np.tile([0.0, 0.0, 1.0], (len(b[0]), 1))
    img, frags = film([a, b], [col_a, col_b], K, R, t, w, h)
    return K, R, t, a, b, img, frags


def _blue(c):
    return np.isfinite(c).all(1) & (c[:, 2] > 0.3)


def test_without_visibility_the_player_in_front_paints_onto_the_jersey():
    """The bug (N1): the facing test alone samples B's blue onto A's front."""
    K, R, t, a, b, img, _ = _two_players()
    old = vertex_colours_from_view(a[0], a[1], K, R, t, img)
    assert _blue(old).sum() > 50


def test_with_visibility_no_occluder_colour_reaches_the_body():
    K, R, t, a, b, img, _ = _two_players()
    new = vertex_colours_from_view(a[0], a[1], K, R, t, img, visibility=True, occluders=[b])
    assert not _blue(new).any()
    # the uncovered half of the front is still sampled, red
    seen = np.isfinite(new).all(1)
    assert seen.sum() > 100
    assert np.all(new[seen, 0] > 0.6)


def test_owner_mask_keeps_only_the_players_own_eroded_pixels():
    K, R, t, a, b, img, frags = _two_players()
    own = frags.mask(0)
    full = vertex_colours_from_view(a[0], a[1], K, R, t, img, owner_mask=own)
    assert not _blue(full).any()                       # B's pixels are not A's
    # the callable form over a window gives the same answer as the array form
    call = vertex_colours_from_view(a[0], a[1], K, R, t, img,
                                    owner_mask=lambda x0, y0, w, h: own[y0:y0 + h, x0:x0 + w])
    assert np.array_equal(np.isnan(full), np.isnan(call))
    assert np.allclose(full[np.isfinite(full)], call[np.isfinite(call)])
    # a vertex whose rounded pixel is on the mask's boundary is dropped (1 px erosion)
    from scipy.ndimage import binary_erosion

    uv, _ = project(a[0], K, R, t)
    r, c = np.rint(uv[:, 1]).astype(int), np.rint(uv[:, 0]).astype(int)
    edge = own & ~binary_erosion(own, np.ones((3, 3), bool))
    on_edge = edge[np.clip(r, 0, own.shape[0] - 1), np.clip(c, 0, own.shape[1] - 1)]
    assert on_edge.any() and np.isnan(full[on_edge]).all()


def test_the_default_is_the_facing_only_sampling_and_occluders_need_visibility():
    K, R, t, a, b, img, _ = _two_players()
    d = vertex_colours_from_view(a[0], a[1], K, R, t, img)
    e = vertex_colours_from_view(a[0], a[1], K, R, t, img, visibility=False, owner_mask=None)
    assert np.array_equal(np.isnan(d), np.isnan(e)) and np.array_equal(d[np.isfinite(d)], e[np.isfinite(e)])
    # visibility keeps a subset of the facing-only vertices, with the same values there
    v = vertex_colours_from_view(a[0], a[1], K, R, t, img, visibility=True)
    kept = np.isfinite(v).all(1)
    assert np.isfinite(d[kept]).all() and np.array_equal(v[kept], d[kept])
    import pytest

    with pytest.raises(ValueError, match="visibility=True"):
        vertex_colours_from_view(a[0], a[1], K, R, t, img, occluders=[b])


def test_film_masks_fails_loudly_on_a_missing_tracked_frame_and_is_empty_on_an_untracked_one(tmp_path):
    import pytest

    from nfl_gsplat.errors import SetupError
    from nfl_gsplat.segment.person_masks import BoxMask, FrameMasks, MaskCache

    cache = MaskCache(tmp_path, "sam2")
    cache.write(FrameMasks(cam="endzone", frame=7, shape=(20, 20), model="sam2",
                           masks={4: BoxMask(pid=4, x0=2, y0=3, mask=np.ones((5, 4), bool))}))
    fm = ap.film_masks(cache, "endzone", 7, boxed_frames={7, 8})
    assert (fm.labels(0, 0, 20, 20) == 4).sum() == 20
    with pytest.raises(SetupError, match="05w_person_masks.py .*--model sam2"):
        ap.film_masks(cache, "endzone", 8, boxed_frames={7, 8})
    with pytest.raises(SetupError):
        ap.film_masks(cache, "endzone", 9)
    empty = ap.film_masks(cache, "endzone", 9, boxed_frames={7, 8})
    assert (empty.labels(0, 0, 5, 5) == -1).all()
