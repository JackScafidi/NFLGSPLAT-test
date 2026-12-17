"""Masks must be exclusive, round-trip through the cache bit for bit, and mark contested pixels."""
import numpy as np
import pytest

from nfl_gsplat.segment import person_masks as pm


def disc(h, w, cy, cx, r, inside=4.0, outside=-4.0):
    yy, xx = np.mgrid[0:h, 0:w]
    return np.where((yy - cy) ** 2 + (xx - cx) ** 2 <= r * r, inside, outside).astype(np.float32)


def test_overlapping_claims_go_to_the_stronger_player_and_close_ones_are_uncertain():
    a = disc(40, 40, 20, 20, 12, inside=6.0)           # player 1 strong
    b = disc(40, 40, 20, 20, 12, inside=2.0)           # player 2 claims the same pixels, weaker
    out = pm.exclusive_masks([(1, 0, 0, a), (2, 15, 0, b)], (100, 100))
    m1, m2 = out[1], out[2]
    both = m1.window(0, 0, 100, 100) & m2.window(0, 0, 100, 100)
    assert not both.any()                              # exclusive
    # the overlap (x 15..32) went to player 1: strong margin, nothing uncertain
    assert m1.window(0, 0, 100, 100)[20, 25] and not m2.window(0, 0, 100, 100)[20, 25]
    assert not m1.uncertain.any() and not m2.uncertain.any()
    close = pm.exclusive_masks([(1, 0, 0, disc(40, 40, 20, 20, 12, inside=3.0)),
                                (2, 15, 0, disc(40, 40, 20, 20, 12, inside=2.5))], (100, 100))
    u = close[1].window(0, 0, 100, 100, uncertain=True) | close[2].window(0, 0, 100, 100, uncertain=True)
    assert u[20, 25]
    assert not close[1].window(0, 0, 100, 100)[20, 25] and not close[2].window(0, 0, 100, 100)[20, 25]
    # outside the overlap each keeps its own pixels
    assert close[1].window(0, 0, 100, 100)[20, 10] and close[2].window(0, 0, 100, 100)[20, 40]


def test_windows_are_clipped_to_the_image():
    out = pm.exclusive_masks([(7, -5, -5, disc(20, 20, 10, 10, 8))], (12, 12))
    m = out[7]
    assert (m.x0, m.y0) == (0, 0) and m.mask.shape == (12, 12)


def test_the_cache_round_trips_and_labels_the_frame(tmp_path):
    out = pm.exclusive_masks([(3, 10, 5, disc(30, 20, 15, 10, 8)), (9, 22, 5, disc(30, 20, 15, 10, 8, 5.0))],
                             (60, 80), scores={3: 0.9, 9: 0.7})
    fm = pm.FrameMasks(cam="endzone", frame=123, shape=(60, 80), model="sam2", masks=out)
    cache = pm.MaskCache(tmp_path, "sam2")
    cache.write(fm)
    assert cache.has("endzone", 123) and cache.frames("endzone") == [123]
    back = cache.read("endzone", 123)
    assert back.shape == (60, 80) and set(back.masks) == {3, 9}
    for pid in (3, 9):
        assert np.array_equal(back.masks[pid].mask, out[pid].mask)
        assert np.array_equal(back.masks[pid].uncertain, out[pid].uncertain)
        assert back.masks[pid].box == out[pid].box
    assert np.isclose(back.masks[9].score, 0.7)
    lab = back.labels(0, 0, 80, 60)
    assert set(np.unique(lab)) <= {pm.NO_OWNER, pm.UNCERTAIN, 3, 9}
    assert lab[20, 20] == 3 and lab[20, 32] == 9
    assert cache.read("endzone", 124) is None


def test_a_cache_from_another_model_is_refused(tmp_path):
    fm = pm.FrameMasks(cam="sideline", frame=1, shape=(10, 10), model="maskrcnn", masks={})
    pm.MaskCache(tmp_path, "maskrcnn").write(fm)
    (tmp_path / "person_masks" / "sam2" / "sideline").mkdir(parents=True)
    src = tmp_path / "person_masks" / "maskrcnn" / "sideline" / "000001.npz"
    (tmp_path / "person_masks" / "sam2" / "sideline" / "000001.npz").write_bytes(src.read_bytes())
    with pytest.raises(ValueError, match="maskrcnn"):
        pm.MaskCache(tmp_path, "sam2").read("sideline", 1)


def test_hand_made_overlapping_masks_are_uncertain_not_given_away():
    a = pm.BoxMask(pid=1, x0=0, y0=0, mask=np.ones((4, 4), bool))
    b = pm.BoxMask(pid=2, x0=2, y0=0, mask=np.ones((4, 4), bool))
    lab = pm.FrameMasks("sideline", 0, (4, 8), "x", {1: a, 2: b}).labels(0, 0, 8, 4)
    assert (lab[:, 2:4] == pm.UNCERTAIN).all()
    assert (lab[:, :2] == 1).all() and (lab[:, 4:6] == 2).all() and (lab[:, 6:] == pm.NO_OWNER).all()
