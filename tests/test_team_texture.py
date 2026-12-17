"""Pooled team textures: only the player's own visible pixels, a robust median that streams, honest fills."""
import numpy as np
import pytest

from nfl_gsplat.compositing import team_texture as tt
from nfl_gsplat.errors import SetupError
from nfl_gsplat.segment.person_masks import BoxMask, FrameMasks
from tests._meshes import cam, ellipsoid, film

W, H = 320, 240
CENTRE = np.array([0.0, 0.0, 0.9])
RADII = np.array([0.25, 0.15, 0.9])
TEMPLATE = ellipsoid(radii=tuple(RADII), centre=(0.0, 0.0, 0.0))      # the shared template, at the origin
V0, FACES = TEMPLATE
BLUE = np.array([0.02, 0.02, 0.8])


def true_a():
    """Team A's kit in linear light: a smooth gradient over the body, no blue."""
    n = V0 / RADII
    return np.stack([0.45 + 0.4 * n[:, 2], 0.2 + 0.15 * n[:, 0], np.full(len(V0), 0.03)], 1)


def scene(k, cam_k):
    """Frame ``k`` through camera ``cam_k``: A (pid 1) walks across, B (pid 2, blue) stands in front of
    part of him. Returns ``(meshes, pids, K, R, t, film display-encoded, FrameMasks of the true owners)``."""
    a = (V0 + CENTRE + [0.06 * k - 0.1, 0.0, 0.0], FACES)
    b = (V0 + CENTRE + [0.35, -1.2, 0.0], FACES)
    K, R, t = [cam([0.0, -10.0, 1.0], f=600.0, w=W, h=H),
               cam([6.0, -8.0, 1.0], f=600.0, w=W, h=H)][cam_k]
    lin, frags = film([a, b], [true_a(), np.tile(BLUE, (len(V0), 1))], K, R, t, W, H,
                      background=(0.05, 0.2, 0.04))
    masks = {pid: BoxMask(pid=pid, x0=0, y0=0, mask=frags.mask(i)) for i, pid in enumerate((1, 2))}
    fm = FrameMasks(cam=str(cam_k), frame=k, shape=(H, W), model="test", masks=masks)
    return [a, b], [1, 2], K, R, t, tt.linear_to_srgb(lin), fm


def pool_team_a(frames=range(4), cams=(0, 1), *, frame_masks=None, film_of=None):
    pool = tt.TeamPool(tt.VertexTexels(FACES, len(V0)))
    for k in frames:
        for c in cams:
            meshes, pids, K, R, t, img, fm = scene(k, c)
            if film_of is not None:
                img = film_of(k, c, img)
            if frame_masks is not None:
                fm = frame_masks(k, c, fm)
            got = tt.frame_samples(meshes, pids, K, R, t, tt.srgb_to_linear(img), fm, pool={1})
            assert 1 in got
            pool.add(got[1])
    return pool


def test_no_colour_of_the_player_in_front_reaches_the_team_texture():
    colour, weight = pool_team_a().estimate()
    seen = weight >= tt.MIN_SEEN_WEIGHT
    assert seen.sum() > 300
    assert np.nanmax(colour[seen, 2]) < 0.06


def test_the_z_buffer_keeps_the_occluder_out_even_when_the_mask_is_a_box():
    """A sloppy mask (A owns his whole box, B's pixels in it included): the z-buffer still decides."""
    def box_mask(k, c, fm):
        m = fm.masks[1].mask
        rows, cols = np.nonzero(m)
        box = np.zeros_like(m)
        box[rows.min():rows.max() + 1, cols.min():cols.max() + 1] = True
        return FrameMasks(cam=fm.cam, frame=fm.frame, shape=fm.shape, model="test",
                          masks={1: BoxMask(pid=1, x0=0, y0=0, mask=box)})
    colour, weight = pool_team_a(frame_masks=box_mask).estimate()
    seen = weight >= tt.MIN_SEEN_WEIGHT
    assert seen.sum() > 300 and np.nanmax(colour[seen, 2]) < 0.06


def test_pooling_frames_and_cameras_recovers_the_kit_on_seen_texels():
    colour, weight = pool_team_a().estimate()
    seen = weight >= tt.MIN_SEEN_WEIGHT
    err = np.abs(tt.linear_to_srgb(colour[seen]) - tt.linear_to_srgb(true_a()[seen]))
    assert np.median(err) < 0.012 and err.max() < 0.06, (np.median(err), err.max())
    # the back is never seen by either camera
    assert not seen[V0[:, 1] > 0.1].any()
    # the second camera sees texels the first does not
    one, w1 = pool_team_a(cams=(0,)).estimate()
    assert (weight >= tt.MIN_SEEN_WEIGHT).sum() > (w1 >= tt.MIN_SEEN_WEIGHT).sum()


def test_a_wrong_frame_in_five_does_not_move_the_median():
    green = tt.linear_to_srgb(np.array([0.05, 0.9, 0.05]))

    def green_once(k, c, img):
        return np.broadcast_to(green, img.shape) if k == 2 else img
    clean, wc = pool_team_a(frames=range(5), cams=(0,)).estimate()
    dirty, wd = pool_team_a(frames=range(5), cams=(0,), film_of=green_once).estimate()
    seen = (wc >= 3 * tt.MIN_SEEN_WEIGHT) & (wd >= 3 * tt.MIN_SEEN_WEIGHT)
    assert seen.sum() > 200
    d = np.abs(tt.linear_to_srgb(dirty[seen]) - tt.linear_to_srgb(clean[seen]))
    # the green frame holds about a fifth of each texel's weight: the median stays within a bin or so
    assert np.median(d) < 1.0 / tt.N_BINS and np.percentile(d, 95) < 2.5 / tt.N_BINS
    # a weighted MEAN would have moved: the green frame is far from the kit
    assert np.nanmax(dirty[seen, 1]) < 0.5


def test_the_streaming_histogram_median_is_within_one_bin_of_the_exact_one():
    rng = np.random.default_rng(3)
    n_tex, n = 50, 4000
    tex = rng.integers(0, n_tex, n)
    vals = rng.uniform(0, 1, (n, 3)) ** 2.2
    w = rng.uniform(0.05, 1.0, n)
    acc = tt.HistogramMedian(n_tex)
    for chunk in np.array_split(np.arange(n), 7):                 # streamed in pieces
        acc.add(tex[chunk], vals[chunk], w[chunk])
    got = acc.median()
    for i in range(n_tex):
        sel = tex == i
        ref = tt.weighted_median(vals[sel], w[sel])
        d = np.abs(tt.linear_to_srgb(got[i]) - tt.linear_to_srgb(ref))
        assert (d <= 1.0 / acc.n_bins + 1e-9).all(), (i, d)
    assert np.allclose(acc.weight, np.bincount(tex, w, minlength=n_tex))
    assert acc.hist.dtype == np.float32 and acc.hist.shape == (n_tex, 3, tt.N_BINS)


def test_twenty_percent_outliers_do_not_move_the_median():
    rng = np.random.default_rng(4)
    acc = tt.HistogramMedian(1)
    good = np.clip(rng.normal(0.6, 0.01, (800, 3)), 0, 1)
    bad = np.tile([0.0, 0.0, 1.0], (200, 1))
    vals = np.vstack([good, bad])
    acc.add(np.zeros(1000, int), vals, np.ones(1000))
    med = tt.linear_to_srgb(acc.median()[0])
    assert np.abs(med - tt.linear_to_srgb(np.median(good, axis=0))).max() < 1.5 / acc.n_bins
    assert np.isnan(tt.HistogramMedian(2).median()).all()


def test_weighted_median_is_exact():
    assert tt.weighted_median([1.0, 2.0, 3.0], [1, 1, 1]) == 2.0
    assert tt.weighted_median([1.0, 2.0, 3.0], [1, 1, 5]) == 3.0
    assert np.allclose(tt.weighted_median([[0.1, 0.9], [0.5, 0.2], [0.3, 0.4]], [2, 1, 1]), [0.1, 0.4])


def test_the_number_window_gets_no_samples():
    pool = tt.TeamPool(tt.VertexTexels(FACES, len(V0)))
    win = V0[:, 2] > 0.3
    meshes, pids, K, R, t, img, fm = scene(0, 0)
    got = tt.frame_samples(meshes, pids, K, R, t, tt.srgb_to_linear(img), fm, pool={1})
    pool.add(got[1], exclude=win)
    _, weight = pool.estimate()
    assert weight[win].sum() == 0 and weight[~win].sum() > 0


def _halves():
    """A symmetric template split into a jersey (top), pants (middle) and socks (bottom cap)."""
    z = V0[:, 2]
    return {"jersey": z > 0.2, "pants": (z <= 0.2) & (z > -0.75), "socks": z <= -0.75}


def test_mirror_map_pairs_left_and_right():
    m = tt.mirror_map(V0)
    assert (m >= 0).all()
    assert np.allclose(V0[m] * [-1, 1, 1], V0, atol=1e-9)
    assert (m[m] == np.arange(len(V0))).all()


def test_fill_uses_the_mirror_then_diffuses_within_regions_then_the_kit():
    regions = _halves()
    red, white, kit_socks = np.array([0.8, 0.05, 0.05]), np.array([0.9, 0.9, 0.9]), np.array([0.1, 0.1, 0.6])
    colour = np.full((len(V0), 3), np.nan)
    seen = np.zeros(len(V0), bool)
    # jersey: only the +x half seen (the mirror fills -x); pants: a patch on the front (diffusion fills)
    j = regions["jersey"] & (V0[:, 0] > 0.01)
    p = regions["pants"] & (V0[:, 1] < -0.1) & (np.abs(V0[:, 2] + 0.25) < 0.2)
    colour[j], colour[p] = red, white
    seen[j | p] = True
    kit = np.zeros((len(V0), 3))
    kit[regions["jersey"]], kit[regions["pants"]], kit[regions["socks"]] = (0.5, 0.5, 0.5), (0.5, 0.5, 0.5), kit_socks
    out, src, counts = tt.fill_unseen(colour, seen, FACES, regions=regions, kit_lin=kit, mirror=tt.mirror_map(V0))
    assert sum(counts.values()) == len(V0)
    assert counts["mirror"] > 50 and counts["diffusion"] > 50 and counts["kit"] == regions["socks"].sum()
    mirrored = src == tt.FILL_MIRROR
    assert (V0[mirrored, 0] < 0).all() and regions["jersey"][mirrored].all()
    # nothing crosses a region: the jersey is all red, the pants all white, the socks the kit's
    assert np.allclose(out[regions["jersey"]], red)
    assert np.allclose(out[regions["pants"]], white)
    assert np.allclose(out[regions["socks"]], kit_socks)
    assert (src[regions["socks"]] == tt.FILL_KIT).all()


def test_diffusion_interpolates_between_known_texels():
    """Two known bands of a region; the unseen band between them gets colours in between, smoothly."""
    regions = {"jersey": np.ones(len(V0), bool)}
    z = V0[:, 2]
    colour = np.full((len(V0), 3), np.nan)
    hi_, lo_ = z > 0.4, z < -0.4
    colour[hi_], colour[lo_] = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    out, src, _ = tt.fill_unseen(colour, hi_ | lo_, FACES, regions=regions, kit_lin=np.zeros((len(V0), 3)))
    mid = ~(hi_ | lo_)
    assert (src[mid] == tt.FILL_DIFFUSION).all()
    assert (out[mid, 0] > 0.05).all() and (out[mid, 2] > 0.05).all()
    near_top = mid & (z > 0.3)
    near_bot = mid & (z < -0.3)
    assert out[near_top, 0].mean() > out[near_bot, 0].mean() + 0.3


def test_the_number_window_is_filled_with_the_pooled_jersey_colour():
    regions = _halves()
    colour = np.full((len(V0), 3), np.nan)
    seen = regions["jersey"].copy()
    colour[seen] = (0.7, 0.1, 0.1)
    win = regions["jersey"] & (np.abs(V0[:, 0]) < 0.1)
    colour[win] = (1.0, 1.0, 1.0)                           # the numbers' ink: must not be used
    out, src, counts = tt.fill_unseen(colour, seen, FACES, regions=regions, kit_lin=np.zeros((len(V0), 3)),
                                      number_window=win)
    assert (src[win] == tt.FILL_NUMBER).all() and counts["number window"] == win.sum()
    assert np.allclose(out[win], (0.7, 0.1, 0.1))


def test_linear_light_round_trips():
    x = np.linspace(0, 1, 1001)
    assert np.allclose(tt.srgb_to_linear(tt.linear_to_srgb(x)), x, atol=1e-12)
    assert np.allclose(tt.linear_to_srgb(tt.srgb_to_linear(x)), x, atol=1e-12)
    assert np.isclose(tt.srgb_to_linear(0.5), 0.214041, atol=1e-6)
    assert np.isclose(tt.srgb_to_linear(0.04045), 0.04045 / 12.92)
    u8 = np.arange(256, dtype=np.uint8)
    assert np.allclose(tt.srgb_to_linear(u8), tt.srgb_to_linear(u8 / 255.0))
    assert np.all(np.diff(tt.srgb_to_linear(x)) > 0)


def test_sharpness_drops_with_blur():
    from scipy.ndimage import gaussian_filter

    rng = np.random.default_rng(5)
    crop = rng.uniform(0, 1, (60, 30))
    g0, g1 = tt.sharpness(crop), tt.sharpness(gaussian_filter(crop, 1.5))
    assert g1 < 0.2 * g0
    assert tt.blur_factor(g1, g0) == pytest.approx(g1 / g0) and tt.blur_factor(g0, g1) == 1.0
    assert tt.blur_factor(float("nan"), g0) == 1.0 and np.isnan(tt.sharpness(crop[:2]))
    assert np.allclose(tt.grey(np.ones((2, 2, 3))), 1.0)


def test_team_textures_save_load_and_fail_loudly(tmp_path):
    with pytest.raises(SetupError, match="not a directory"):
        tt.load_team_textures(tmp_path / "nope")
    with pytest.raises(SetupError, match="05x_team_textures"):
        tt.load_team_textures(tmp_path)
    lin = np.tile([0.214041, 0.0, 1.0], (len(V0), 1))
    src = np.zeros(len(V0), np.int8)
    path = tt.save_team_texture(tmp_path, "KC", lin, np.ones(len(V0)), src, {"frames": 3})
    assert path.name == "team_KC.npz"
    tex = tt.load_team_textures(tmp_path, n_vertices=len(V0))
    assert set(tex) == {"KC"} and np.allclose(tex["KC"][0], [0.5, 0.0, 1.0], atol=1e-6)
    with pytest.raises(SetupError, match="vertices"):
        tt.load_team_textures(tmp_path, n_vertices=len(V0) + 1)
    with pytest.raises(ValueError):
        tt.team_path(tmp_path, "../KC")


def test_masks_of_another_size_than_the_frame_fail_loudly():
    box = BoxMask(pid=1, x0=2, y0=2, mask=np.ones((4, 4), bool))
    fm = FrameMasks(cam="sideline", frame=3, shape=(H, W), model="m", masks={1: box})
    tt.check_mask_shape(fm, (H, W, 3), "sideline", 3)                       # same size: fine
    with pytest.raises(SetupError, match="05w_person_masks"):
        tt.check_mask_shape(fm, (H * 2, W * 2, 3), "sideline", 3)
    tt.check_mask_shape(FrameMasks(cam="sideline", frame=3, shape=(0, 0), model="m"), (H, W, 3), "sideline", 3)
