"""The silhouette ruler must score a drawn body that matches its film mask as perfect, see a misplaced or
mis-sized one, and neither punish nor credit a body for a neighbour in front of it."""
import json

import numpy as np
import pytest

from nfl_gsplat.eval import silhouette as sil
from nfl_gsplat.segment.person_masks import UNCERTAIN, BoxMask, FrameMasks, MaskCache

W, H = 640, 480


def cam(centre=(0.0, -12.0, 1.0), f=900.0, target=(0.0, 0.0, 0.9)):
    centre = np.asarray(centre, float)
    fwd = np.asarray(target, float) - centre
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    R = np.vstack([right, down, fwd])
    K = np.array([[f, 0, W / 2.0], [0, f, H / 2.0], [0, 0, 1.0]])
    return K, R, -R @ centre


def ellipsoid(radii=(0.25, 0.15, 0.9), centre=(0.0, 0.0, 0.9), n_lat=32, n_lon=48):
    lat = np.linspace(0, np.pi, n_lat + 1)[1:-1]
    lon = np.linspace(0, 2 * np.pi, n_lon, endpoint=False)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    ring = np.stack([np.sin(la) * np.cos(lo), np.sin(la) * np.sin(lo), np.cos(la)], -1).reshape(-1, 3)
    v = np.vstack([[0, 0, 1.0], ring, [0, 0, -1.0]]) * np.asarray(radii) + np.asarray(centre)
    top, bot = 0, len(v) - 1
    idx = lambda i, j: 1 + i * n_lon + (j % n_lon)   # noqa: E731
    f = []
    for j in range(n_lon):
        f += [[top, idx(0, j), idx(0, j + 1)], [bot, idx(n_lat - 2, j + 1), idx(n_lat - 2, j)]]
    for i in range(n_lat - 2):
        for j in range(n_lon):
            a, b, c, d = idx(i, j), idx(i, j + 1), idx(i + 1, j), idx(i + 1, j + 1)
            f += [[a, d, b], [a, c, d]]
    return v, np.asarray(f, np.int64)


def film_from(bodies, *, full=False, shift=(0, 0), cam_name="sideline", frame=0, ids=None):
    """Film masks made from drawn silhouettes (what a perfect render would match), optionally shifted."""
    ids = ids or {}
    masks = {}
    for pid, b in bodies.items():
        m = b.full if full else b.visible
        masks[ids.get(pid, pid)] = BoxMask(pid=ids.get(pid, pid), x0=b.x0 + shift[0], y0=b.y0 + shift[1], mask=m.copy())
    return FrameMasks(cam=cam_name, frame=frame, shape=(H, W), model="test", masks=masks)


@pytest.fixture
def scene():
    K, R, t = cam()
    meshes = {1: ellipsoid(centre=(0.0, 0.0, 0.9)),          # behind
              2: ellipsoid(centre=(0.2, -2.0, 0.9)),         # in front, overlapping 1
              3: ellipsoid(centre=(3.0, 0.0, 0.9))}          # alone
    return K, R, t, meshes, sil.drawn_silhouettes(meshes, K, R, t, (H, W))


def test_front_body_hides_the_one_behind_and_an_isolated_body_is_whole(scene):
    *_, d = scene
    assert set(d) == {1, 2, 3}
    assert d[1].visible.sum() < 0.9 * d[1].full.sum()
    assert np.array_equal(d[2].visible, d[2].full)
    assert np.array_equal(d[3].visible, d[3].full)
    assert d[3].full.sum() > 1000
    # the two windows share no pixel claimed by both
    x0, y0, w, h = 0, 0, W, H
    assert not (d[1].window(x0, y0, w, h) & d[2].window(x0, y0, w, h)).any()


def test_a_render_that_matches_the_film_scores_one(scene):
    *_, d = scene
    film = film_from(d)
    r = sil.score_body(d[3], [d[1], d[2]], film, [3])
    assert r["iou"] == pytest.approx(1.0)
    assert r["biou"] == pytest.approx(1.0)
    assert r["precision"] == r["recall"] == pytest.approx(1.0)
    assert r["dx_px"] == pytest.approx(0.0) and r["dy_px"] == pytest.approx(0.0)
    assert r["height_ratio"] == pytest.approx(1.0)
    assert r["visible"] == pytest.approx(1.0)


def test_a_misplaced_body_shows_its_offset_and_keeps_its_height(scene):
    *_, d = scene
    film = film_from(d, shift=(6, 0))
    r = sil.score_body(d[3], [], film, [3])
    assert r["iou"] < 0.9
    assert r["biou"] < r["iou"]                 # the boundary is more sensitive than the interior
    assert r["dx_px"] == pytest.approx(-6.0, abs=0.01)
    assert r["height_ratio"] == pytest.approx(1.0)


def test_a_body_drawn_too_fat_loses_precision_not_recall():
    K, R, t = cam()
    thin = sil.drawn_silhouettes({7: ellipsoid()}, K, R, t, (H, W))
    fat = sil.drawn_silhouettes({7: ellipsoid(radii=(0.35, 0.21, 0.9))}, K, R, t, (H, W))
    r = sil.score_body(fat[7], [], film_from(thin), [7])
    assert r["recall"] == pytest.approx(1.0)
    assert r["precision"] < 0.85
    assert r["drawn_outside_px"] > 0 and r["film_outside_px"] == 0


def test_a_body_is_not_punished_for_the_drawn_body_in_front_of_it(scene):
    *_, d = scene
    # the film shows the back player's whole body (e.g. the man in front is drawn there but not on film)
    film = film_from({1: d[1]}, full=True)
    r = sil.score_body(d[1], [d[2], d[3]], film, [1])
    assert r["excluded_drawn_other_px"] > 0
    assert r["iou"] == pytest.approx(1.0)
    assert r["visible"] < 0.9


def test_pixels_the_film_gives_another_player_or_marks_uncertain_are_left_out(scene):
    *_, d = scene
    film = film_from({3: d[3]})
    b = d[3]
    # another player's film mask over the body's left half, and an uncertain strip over its feet
    h, w = b.full.shape
    left = np.zeros_like(b.full)
    left[:, : w // 2] = True
    film.masks[99] = BoxMask(pid=99, x0=b.x0, y0=b.y0, mask=left)
    feet = np.zeros_like(b.full)
    feet[-10:, :] = True
    film.masks[3] = BoxMask(pid=3, x0=b.x0, y0=b.y0, mask=b.full & ~left & ~feet, uncertain=feet)
    r = sil.score_body(b, [], film, [3])
    assert r["excluded_film_other_px"] > 0
    assert r["excluded_uncertain_px"] > 0
    assert r["iou"] == pytest.approx(1.0)
    assert film.labels(b.x0, b.y0, w, h)[-1, -1] in (UNCERTAIN, -1)


def test_a_stitched_body_is_matched_to_whichever_member_the_film_has(scene):
    *_, d = scene
    film = film_from({3: d[3]}, ids={3: 41})
    r = sil.score_body(d[3], [], film, [17, 41])
    assert r["film_id"] == 41 and r["iou"] == pytest.approx(1.0)
    assert sil.score_body(d[3], [], film, [17]) is None


def test_boundary_band_scales_with_box_height(scene):
    *_, d = scene
    r = sil.score_body(d[3], [], film_from(d), [3])
    assert r["biou_d"] == max(1, round(0.02 * r["box_px"]))
    disc = np.zeros((60, 60), bool)
    yy, xx = np.mgrid[:60, :60]
    disc[(yy - 30) ** 2 + (xx - 30) ** 2 <= 20 ** 2] = True
    band = sil.inner_boundary(disc, 3)
    assert band.sum() < disc.sum() and (band <= disc).all()
    assert not band[30, 30] and band[30, 10]
    # a mask touching the array edge still has a boundary there
    edge = np.ones((10, 10), bool)
    assert sil.inner_boundary(edge, 1)[0].all()


def test_a_reference_segmenter_gives_the_agreement_floor(scene):
    *_, d = scene
    film = film_from({3: d[3]})
    ref = film_from({3: d[3]}, shift=(3, 0))
    r = sil.score_body(d[3], [], film, [3], ref=ref)
    assert 0.5 < r["ref_agreement_iou"] < 1.0


def test_export_round_trip_and_end_to_end_scores(tmp_path, scene):
    *_, d = scene
    exp = sil.SilhouetteExport(tmp_path / "sil")
    exp.write("sideline", 5, 5, d, (H, W))
    exp.write("endzone", 12, 5, d, (H, W))       # endzone camera frame = timeline frame + clip offset
    exp.write("sideline", 6, 6, d, (H, W))       # no film masks for this frame
    exp.finish(teams={1: "KC", 2: "BAL", 3: "KC"}, members={1: [1, 50]}, offsets={"sideline": 0, "endzone": 7})
    idx = json.loads((tmp_path / "sil" / "index.json").read_text())
    assert idx["frames"]["endzone"] == {"12": 5} and idx["members"]["1"] == [1, 50]
    frame, shape, back = sil.read_drawn(tmp_path / "sil", "endzone", 12)
    assert frame == 5 and shape == (H, W)
    for p in d:
        assert np.array_equal(back[p].visible, d[p].visible) and np.array_equal(back[p].full, d[p].full)
        assert (back[p].x0, back[p].y0) == (d[p].x0, d[p].y0)

    cache = MaskCache(tmp_path / "play", "test")
    film = film_from(d, ids={1: 50}, frame=5)
    film.masks[77] = BoxMask(pid=77, x0=0, y0=0, mask=np.ones((5, 5), bool))     # a player never drawn
    cache.write(film)
    film.cam, film.frame = "endzone", 12
    del film.masks[2]                                                               # no mask for body 2 here
    cache.write(film)
    rows, cov = sil.score(tmp_path / "sil", cache)
    assert len(rows) == 3 + 2
    assert set(rows["cam"]) == {"sideline", "endzone"}
    assert (rows["iou"] > 0.999).all()
    assert rows.loc[rows["pid"] == 1, "film_id"].unique().tolist() == [50]
    assert cov["sideline"] == {"frames_without_film_masks": 1, "drawn_without_film_mask": 0, "film_masks_not_drawn": 1}
    assert cov["endzone"]["drawn_without_film_mask"] == 1
    s = sil.summarise(rows, coverage=cov, live=(0, 10), min_box_px=10, min_visible=0.0)
    assert s["by_cam"]["sideline"]["iou"]["p50"] == pytest.approx(1.0)
    assert s["by_cam"]["sideline"]["live"]["iou"]["n"] == 3
    assert set(s["by_cam"]["sideline"]["by_team"]) == {"KC", "BAL"}
    json.dumps(s)


def test_masks_at_another_resolution_than_the_drawn_frame_are_refused(tmp_path, scene):
    *_, d = scene
    exp = sil.SilhouetteExport(tmp_path / "sil")
    exp.write("sideline", 5, 5, d, (H, W))
    exp.finish(teams={}, members={}, offsets={"sideline": 0})
    film = film_from(d, frame=5)
    film.shape = (H // 2, W // 2)                   # the video was a smaller cut than the solved cameras
    cache = MaskCache(tmp_path / "play", "test")
    cache.write(film)
    with pytest.raises(ValueError, match="different scales"):
        sil.score(tmp_path / "sil", cache, cams=("sideline",))


def test_missing_or_stale_exports_fail_loudly(tmp_path):
    with pytest.raises(FileNotFoundError, match="--export-silhouettes"):
        sil.load_index(tmp_path)
    (tmp_path / "index.json").write_text(json.dumps({"version": 99}))
    with pytest.raises(ValueError, match="version"):
        sil.load_index(tmp_path)


def test_summary_gates_small_and_hidden_rows_and_lists_dips():
    import pandas as pd

    rng = np.random.default_rng(0)
    n = 40
    df = pd.DataFrame({"cam": "sideline", "pid": np.repeat([1, 2], n // 2), "frame": np.tile(np.arange(n // 2), 2),
                       "team": "KC", "iou": 0.8 + rng.normal(0, 0.01, n), "biou": 0.6, "min_iou_biou": 0.6,
                       "precision": 0.85, "recall": 0.9, "height_ratio": 1.0, "dx_px": 0.0, "dy_px": 0.0,
                       "box_px": 120.0, "visible": 1.0})
    df.loc[3, "iou"] = 0.3                       # one bad frame for player 1
    df.loc[5, "box_px"] = 40.0                   # too small: not in the headline
    df.loc[6, "visible"] = 0.2                   # mostly hidden: not in the headline
    s = sil.summarise(df)
    assert s["by_cam"]["sideline"]["rows"] == {"all": n, "gated": n - 2}
    assert s["dips"]["n"] == 1 and s["dips"]["first"][0]["frame"] == 3
    assert "<80" not in s["by_cam"]["sideline"]["by_height"]
    assert s["by_cam"]["sideline"]["by_height"]["0-80px"]["n"] == 1


def _ruler():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "07o_silhouette_accuracy.py"
    spec = importlib.util.spec_from_file_location("silhouette_script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_ruler_script_writes_its_summary_and_joins_the_joint_rulers(tmp_path, scene, capsys):
    from nfl_gsplat.errors import SetupError

    *_, d = scene
    play = tmp_path / "play"
    play.mkdir()
    (play / "play_end.json").write_text(json.dumps({"start": 0, "end": 10}))
    exp = sil.SilhouetteExport(tmp_path / "sil")
    exp.write("sideline", 4, 4, d, (H, W))
    exp.finish(teams={1: "KC", 2: "BAL", 3: "KC"}, members={}, offsets={"sideline": 0, "endzone": 0})
    script = _ruler()
    args = ["--play-dir", str(play), "--silhouettes", str(tmp_path / "sil"), "--masks", "test",
            "--out", str(tmp_path / "out"), "--min-box-px", "10"]
    with pytest.raises(SetupError, match="--frames-from"):
        script.main(args)                                               # no masks yet
    MaskCache(play, "test").write(film_from(d, frame=4))
    joint = tmp_path / "film_accuracy.json"
    with pytest.raises(SetupError, match="07n"):
        script.main(args + ["--into", str(joint)])
    joint.write_text(json.dumps({"by_cam": {}}))
    assert script.main(args + ["--into", str(joint)]) == 0
    s = json.loads((tmp_path / "out" / "silhouette.json").read_text())
    assert s["by_cam"]["sideline"]["iou"]["p50"] == pytest.approx(1.0)
    assert json.loads(joint.read_text())["silhouette"]["masks"] == "test"
    assert "IoU p50 1.000" in capsys.readouterr().out
