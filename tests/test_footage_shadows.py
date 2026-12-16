"""field.footage_texture: players and their shadows never reach the turf.

A synthetic play: the regulation field seen by a sideline-like camera,
players drawn as dark boxes standing on the ground, each throwing a dark
elliptical shadow lobe along SHADOW_AZ on the ground beside the feet. One
player stands still the whole time (a lineman), four run across.
"""
import numpy as np
import pytest

from nfl_gsplat.field import footage_texture as ft
from nfl_gsplat.field.procedural_field import render_field_texture, texture_extent

RES = 0.25
W, H = 640, 360
SHADOW_AZ = -30.0                     # deg from +x toward +y: toward the camera's side, so visible
SHADOW_LEN = 3.2                      # m, foot to tip
SHADOW_GAIN = 0.6                     # ground luminance inside the shadow
STILL = (0.0, 3.0)                    # on the 50-yard line, all play long
PLAYER_BGR = (40, 35, 30)


def WALKER(i):                        # noqa: N802 - a position, like STILL
    return (6.0 - 0.08 * i, -5.0)


def _pure_turf(field):
    """Texels whose 3x3 neighbourhood is exactly the turf colour (no paint,
    no anti-aliased numeral edge)."""
    import cv2

    turf = field[_texel(-20.0, -8.0)]
    m = (field == turf).all(axis=-1).astype(np.uint8)
    return cv2.erode(m, np.ones((3, 3), np.uint8)) > 0


def _camera(eye=(0.0, -40.0, 20.0), target=(0.0, 0.0, 0.0)):
    from nfl_gsplat.compositing.preview_cpu import intrinsics, look_at

    R, t = look_at(np.array(eye), np.array(target))
    return intrinsics(W, H, fov_deg=60.0), R, t


def _ground_xy(shape, extent=None):
    extent = texture_extent() if extent is None else extent
    h, w = shape[:2]
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    x_min, _x_max, _y_min, y_max = extent
    return x_min + (cols + 0.5) * RES, y_max - (rows + 0.5) * RES


def _shadow_mask(gx, gy, foot, az=SHADOW_AZ, length=SHADOW_LEN, half_width=0.35):
    a = np.radians(az)
    along = (gx - foot[0]) * np.cos(a) + (gy - foot[1]) * np.sin(a)
    across = -(gx - foot[0]) * np.sin(a) + (gy - foot[1]) * np.cos(a)
    half = length / 2.0
    return ((along - half) / half) ** 2 + (across / half_width) ** 2 <= 1.0


def _player_box(K, R, t, foot, height=1.9):
    from nfl_gsplat.compositing.appearance import project

    uv, _ = project(np.array([[foot[0], foot[1], 0.0], [foot[0], foot[1], height]]), K, R, t)
    (uf, vf), (_uh, vh) = uv
    half_w = 0.22 * (vf - vh)
    return (uf - half_w, vh, uf + half_w, vf)


def _render(field, feet, K, R, t, *, gain=(1.0, 1.0, 1.0), shadows=True, noise=0.0, seed=0):
    """``(image, boxes)``: the field with the players' shadows, seen by the
    camera, with each player painted over their box, plus sensor noise."""
    import cv2

    ground = field.astype(np.float32)
    if shadows:
        gx, gy = _ground_xy(field.shape)
        for foot in feet:
            ground[_shadow_mask(gx, gy, foot)] *= SHADOW_GAIN
    M = ft.ground_homography(K, R, t) @ ft.texel_to_ground(RES, texture_extent())
    img = cv2.warpPerspective(np.clip(ground, 0, 255).astype(np.uint8), M, (W, H), flags=cv2.INTER_LINEAR)
    img = img.astype(np.float32) * np.asarray(gain, np.float32)
    if noise > 0:
        img += np.random.default_rng(seed).normal(0.0, noise, img.shape).astype(np.float32)
    img = np.clip(np.rint(img), 0, 255).astype(np.uint8)
    boxes = []
    for foot in feet:
        x1, y1, x2, y2 = _player_box(K, R, t, foot)
        img[int(np.floor(y1)):int(np.ceil(y2)) + 1, int(np.floor(x1)):int(np.ceil(x2)) + 1] = PLAYER_BGR
        boxes.append((x1, y1, x2, y2))
    return img, boxes


def _play(n_frames=24):
    """Frames ``(texture, valid)``, feet (ground) and the clean field."""
    field = render_field_texture(RES, mow_stripes=False)
    K, R, t = _camera()
    frames, feet = [], []
    for i in range(n_frames):
        # Two run, two walk: a walker's shadow covers a texel in over half
        # the frames, where the median keeps it.
        movers = [(-14.0 + 0.75 * i, -6.0), (-18.0 + 0.75 * i, 12.0), WALKER(i),
                  (16.0 - 0.25 * i, 8.0)]
        players = [STILL] + movers
        img, boxes = _render(field, players, K, R, t, noise=3.0, seed=i)
        frames.append(ft.warp_frame(img, K, R, t, res_m=RES, boxes=boxes))
        feet.append(ft.foot_points(boxes, K, R, t))
    return frames, feet, field


@pytest.fixture(scope="module")
def play():
    frames, feet, field = _play()
    est = ft.estimate_ground(frames, feet, res_m=RES)
    return frames, feet, field, est


def _texel(x, y):
    (c, r), = ft.ground_to_texel([[x, y]], RES, texture_extent())
    return int(round(r)), int(round(c))


def _offset(x, y):
    return STILL[0] + x, STILL[1] + y


def test_foot_points_land_on_the_ground_where_the_player_stands():
    K, R, t = _camera()
    box = _player_box(K, R, t, (4.0, -3.0))
    xy = ft.foot_points([box], K, R, t)
    assert np.allclose(xy, [[4.0, -3.0]], atol=0.05), xy
    above = (300.0, -400.0, 320.0, -300.0)                   # above the horizon
    assert np.isnan(ft.foot_points([above], K, R, t)).all()


def test_stamp_puts_the_kernel_on_the_texel_and_clips_at_the_edge():
    k = np.zeros((5, 5), bool)
    k[2, 4] = True                                           # two texels right of the centre
    m = ft.stamp((10, 10), [[3.0, 6.0], [np.nan, 1.0], [9.0, 0.0]], k)
    assert m[6, 5] and m.sum() == 1                          # (9, 0) puts it off the right edge


def test_warp_takes_no_texel_that_blends_in_a_box():
    """The colour is bilinear over 2x2 pixels: a texel whose sample touches
    the box must not be valid (the nearest-neighbour mask let them in)."""
    import cv2

    K, R, t = _camera()
    img = np.full((H, W, 3), 100, np.uint8)
    box = (300.3, 150.6, 340.4, 250.2)
    m = ft.people_mask(img.shape, [box])
    img[m] = 255
    tex, valid = ft.warp_frame(img, K, R, t, res_m=0.1, boxes=[box])
    assert valid.any() and tex[valid].max() <= 100
    # The previous nearest-neighbour mask kept blended texels.
    M = ft.ground_homography(K, R, t) @ ft.texel_to_ground(0.1, texture_extent())
    _t, geo = ft.warp_frame(img, K, R, t, res_m=0.1)
    old_free = cv2.warpPerspective((~m).astype(np.uint8), M, tex.shape[1::-1],
                                   flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP).astype(bool)
    assert tex[geo & old_free].max() > 100


def test_shorth_keeps_the_turf_where_the_median_is_pulled_by_dark_outliers():
    rng = np.random.default_rng(1)
    h, w, n = 40, 40, 20
    turf = np.array([60.0, 125.0, 55.0])
    frames = []
    for i in range(n):
        noise = rng.normal(0.0, 8.0, (h, w, 1))
        tex = turf + noise
        if i < 8:                                            # 40 % dark: a body or a shadow
            tex = turf * 0.35 + rng.normal(0.0, 3.0, (h, w, 1))
        frames.append((np.clip(np.rint(tex), 0, 255).astype(np.uint8), np.ones((h, w), bool)))
    sh, count = ft.shorth_texture(frames, min_count=8)
    md, _ = ft.median_texture(frames, min_count=8)
    err_sh = (sh.astype(float) - turf).mean(axis=(0, 1))
    err_md = (md.astype(float) - turf).mean(axis=(0, 1))
    assert np.all(np.abs(err_sh) < 2.0), err_sh
    assert np.all(err_md < -4.0), err_md                     # the median is dragged dark
    assert (count == n).all()


def test_shorth_matches_the_median_without_outliers_and_honours_masks():
    rng = np.random.default_rng(2)
    frames = [(rng.integers(90, 110, (6, 7, 3), dtype=np.uint8), np.ones((6, 7), bool)) for _ in range(15)]
    sh, _ = ft.shorth_texture(frames, min_count=8)
    md, _ = ft.median_texture(frames, min_count=8)
    assert np.abs(sh.astype(int) - md.astype(int)).mean() < 3.0
    masks = [np.zeros((6, 7), bool) if i < 10 else np.ones((6, 7), bool) for i in range(15)]
    sh2, count = ft.shorth_texture(frames, min_count=8, masks=masks)
    assert (count == 5).all() and (sh2 == 0).all()           # below min_count: zero, as the median


def test_shorth_is_the_old_estimate_when_no_sample_is_bad():
    """The existing median test, through the new estimate."""
    h, w = 8, 10
    base = np.full((h, w, 3), 100, np.uint8)
    frames = []
    for i in range(9):
        img = base.copy()
        img[2, i] = 255
        valid = np.ones((h, w), bool)
        valid[7, :] = i < 3
        frames.append((img, valid))
    est, count = ft.shorth_texture(frames, min_count=8)
    assert (est[:7] == 100).all() and (count[7] == 3).all() and (est[7] == 0).all()


def test_template_finds_the_shadow_lobe_in_its_direction(play):
    _frames, _feet, _field, est = play
    assert est.shadow_template is not None and est.shadow_template.any()
    az = est.shadow_azimuths_deg
    assert len(az) >= 1
    d = np.abs((az[0] - SHADOW_AZ + 180.0) % 360.0 - 180.0)
    assert d < 15.0, az
    assert 2.0 < est.shadow_lengths_m[0] < 4.5, est.shadow_lengths_m
    k = est.shadow_template.shape[0] // 2

    def at(dist, az_deg):
        a = np.radians(az_deg)
        return est.shadow_template[k - int(round(dist * np.sin(a) / RES)), k + int(round(dist * np.cos(a) / RES))]

    assert at(2.5, SHADOW_AZ) and not at(2.5, SHADOW_AZ + 180.0) and not at(2.5, SHADOW_AZ + 90.0)


def test_shadow_of_a_still_player_does_not_reach_the_turf(play):
    """The lineman's shadow is in every frame: the median keeps it dark; the
    footprint masks it and the hole is filled with turf."""
    frames, _feet, field, est = play
    filled_tex, filled = ft.fill_holes(est.texture, est.count, res_m=RES)
    old, old_count = ft.median_texture(frames)
    turf = field[_texel(-20.0, -8.0)].astype(float)          # far from anyone
    errs_new, errs_old = [], []
    for dist in (1.8, 2.4, 2.9):
        a = np.radians(SHADOW_AZ)
        rc = _texel(*_offset(dist * np.cos(a), dist * np.sin(a)))
        assert old_count[rc] >= ft.MIN_COUNT                 # the old estimate took it ...
        errs_old.append(np.abs(old[rc].astype(float) - turf).max())
        assert filled[rc] or est.count[rc] >= ft.MIN_COUNT
        errs_new.append(np.abs(filled_tex[rc].astype(float) - turf).max())
    assert min(errs_old) > 25.0, errs_old                    # ... dark: the shadow
    assert max(errs_new) < 8.0, errs_new


def test_moving_players_and_their_shadows_leave_no_trace(play):
    frames, _feet, field, est = play
    filled_tex, filled = ft.fill_holes(est.texture, est.count, res_m=RES)
    gx, _gy = _ground_xy(field.shape)
    turf = _pure_turf(field) & (np.abs(gx) < 25)
    done = turf & ((est.count >= ft.MIN_COUNT) | filled)
    err = np.abs(filled_tex[done].astype(float) - field[done].astype(float)).max(axis=1)
    assert done.sum() > 0.5 * turf.sum() and err.max() < 12.0, (done.sum(), turf.sum(), err.max())
    # The walker's shadow covers some texels in 17 of 24 frames: the median keeps it.
    old, _ = ft.median_texture(frames)
    a = np.radians(SHADOW_AZ)
    pure = _pure_turf(field)
    cands = [_texel(WALKER(i)[0] + d * np.cos(a), WALKER(i)[1] + d * np.sin(a))
             for i in (12, 11, 13, 10, 14) for d in (2.4, 2.0, 2.8)]
    rc = next(c for c in cands if pure[c])
    assert np.abs(old[rc].astype(float) - field[rc].astype(float)).max() > 25.0, old[rc]
    assert np.abs(filled_tex[rc].astype(float) - field[rc].astype(float)).max() < 8.0, filled_tex[rc]


def test_a_texel_under_a_player_all_play_is_filled_from_the_turf_around_it(play):
    _frames, _feet, field, est = play
    rc = _texel(*_offset(-0.5, 1.0))                         # beside the feet, off the paint
    assert _pure_turf(field)[rc]
    assert est.count[rc] < ft.MIN_COUNT                      # never seen
    filled_tex, filled = ft.fill_holes(est.texture, est.count, res_m=RES)
    assert filled[rc]
    assert np.abs(filled_tex[rc].astype(float) - field[rc].astype(float)).max() < 6.0
    procedural = np.zeros_like(field)
    procedural[:] = (0, 0, 255)                              # red: impossible to miss
    comp = ft.composite(procedural, filled_tex, est.count, filled=filled)
    assert np.abs(comp[rc].astype(float) - field[rc].astype(float)).max() < 8.0
    # Without the fill the old composite shows the procedural field there.
    old = ft.composite(procedural, est.texture, est.count)
    assert old[rc][2] > 200


def test_paint_lines_continue_through_a_filled_hole(play):
    _frames, _feet, field, est = play
    filled_tex, filled = ft.fill_holes(est.texture, est.count, res_m=RES)
    cov = ft.paint_coverage(RES, field.shape)
    # A 4-inch line covers a fraction of a 0.25 m texel once the paint is drawn as area
    # coverage, so scale the expected contrast by the coverage instead of asking for white.
    line = filled & (cov > 0.3)
    assert line.sum() >= 4                                   # the 50-yard line crosses the hole
    turf = filled & (cov == 0)
    contrast = filled_tex[line].astype(float).mean() - filled_tex[turf].astype(float).mean()
    assert contrast > 60 * float(cov[line].mean()), contrast


def test_holes_are_not_extended_past_the_footage_edge():
    count = np.zeros((60, 80), int)
    count[10:50, 10:70] = 20
    count[28:32, 38:42] = 0                                  # a 1 m hole at 0.25 m
    holes = ft.hole_mask(count, res_m=RES, fill_max_m=1.0)
    assert holes[28:32, 38:42].all() and holes.sum() == 16
    assert not holes[:10].any() and not holes[:, :10].any()


def test_gain_compensation_evens_two_cameras():
    field = render_field_texture(RES, mow_stripes=False)
    cam_a, cam_b = _camera(), _camera(eye=(20.0, -40.0, 20.0), target=(20.0, 0.0, 0.0))
    gain_b = (0.6, 0.7, 0.8)
    frames, feet = [], []
    for cam, gain, n in ((cam_a, (1.0, 1.0, 1.0), 12), (cam_b, gain_b, 8)):
        K, R, t = cam
        img, _ = _render(field, [], K, R, t, gain=gain, shadows=False)
        for _ in range(n):
            frames.append(ft.warp_frame(img, K, R, t, res_m=RES))
            feet.append(np.zeros((0, 2)))
    gx, _gy = _ground_xy(field.shape)
    only_a = (gx > -22) & (gx < -12)
    only_b = (gx > 30) & (gx < 40)
    turf = _pure_turf(field)

    def level(est, sel):
        sel = sel & (est.count >= 8) & turf
        return np.median(est.texture[sel].astype(float) / field[sel].astype(float), axis=0)

    plain = ft.estimate_ground(frames, feet, res_m=RES, min_count=8)
    comp = ft.estimate_ground(frames, feet, res_m=RES, min_count=8, gain_compensate=True)
    r_plain = level(plain, only_b) / level(plain, only_a)
    r_comp = level(comp, only_b) / level(comp, only_a)
    assert np.allclose(r_plain, gain_b, atol=0.03), r_plain
    assert np.allclose(r_comp, 1.0, atol=0.03), r_comp
    assert comp.gains.shape == (20, 3) and np.allclose(comp.gains[12:], 1 / np.array(gain_b), atol=0.03)


def test_sequential_reading_matches_seeking(tmp_path):
    import cv2

    path = tmp_path / "clip.mp4"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (64, 48))
    if not vw.isOpened():
        pytest.skip("no mp4v encoder in this OpenCV build")
    for i in range(30):
        frame = np.full((48, 64, 3), 8 * i, np.uint8)
        frame[:, : i + 2] = 255 - 8 * i
        vw.write(frame)
    vw.release()
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened() or int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) < 30:
        pytest.skip("no mp4v decoder in this OpenCV build")
    seek = {}
    for f in range(0, 30, 3):
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, img = cap.read()
        assert ok
        seek[f] = img
    cap.release()
    got = dict(ft.sampled_frames(path, 30, 3, keep=lambda f: f != 9))
    assert sorted(got) == [f for f in range(0, 30, 3) if f != 9]
    for f, img in got.items():
        assert np.abs(img.astype(int) - seek[f].astype(int)).mean() < 1.0, f
        assert abs(float(img[:, 40:].mean()) - 8 * f) < 4.0     # it is frame f
    assert len(dict(ft.sampled_frames(path, 100, 7))) == 5       # stops at the end of the video


def _striped_view(period_m=0.2):
    """A close camera over turf painted in stripes finer than a 0.25 m texel,
    rendered by 4x4 supersampling (no aliasing in the image itself)."""
    K, R, t = _camera(eye=(0.0, -12.0, 6.0), target=(0.0, 0.0, 0.0))
    Hinv = np.linalg.inv(ft.ground_homography(K, R, t))
    acc = np.zeros((H, W), np.float64)
    for dy in (0.125, 0.375, 0.625, 0.875):
        for dx in (0.125, 0.375, 0.625, 0.875):
            vv, uu = np.mgrid[0:H, 0:W]
            p = np.stack([uu + dx - 0.5, vv + dy - 0.5, np.ones((H, W))], -1) @ Hinv.T
            x = p[..., 0] / p[..., 2]
            acc += np.where((p[..., 2] > 0) & (np.floor(x / (period_m / 2)) % 2 == 0), 255.0, 0.0)
    img = np.repeat((acc / 16.0)[..., None], 3, axis=2)
    return np.clip(np.rint(img), 0, 255).astype(np.uint8), (K, R, t)


def test_prefilter_removes_aliasing_where_a_texel_covers_many_pixels():
    img, (K, R, t) = _striped_view()
    plain, valid_p = ft.warp_frame(img, K, R, t, res_m=RES)
    pre, valid_f = ft.warp_frame(img, K, R, t, res_m=RES, prefilter=True)
    M = ft.ground_homography(K, R, t) @ ft.texel_to_ground(RES, texture_extent())
    rows, cols = np.mgrid[0:plain.shape[0], 0:plain.shape[1]]
    wgt = np.stack([cols, rows, np.ones_like(cols)], -1).astype(float) @ M.T
    side = np.sqrt(np.abs(np.linalg.det(M)) / np.abs(wgt[..., 2]) ** 3)
    near = valid_p & valid_f & (side > 3.0)                 # 3+ pixels per texel side
    assert near.sum() > 200
    # The truth is the stripes' mean, 127.5, everywhere.
    err_plain = np.abs(plain[near][:, 1].astype(float) - 127.5).mean()
    err_pre = np.abs(pre[near][:, 1].astype(float) - 127.5).mean()
    assert err_pre < 0.35 * err_plain and err_pre < 20.0, (err_pre, err_plain)
    assert valid_f.sum() > 0.9 * valid_p.sum()


def test_05l_writes_the_filled_texture_and_the_shadow_lobes(tmp_path, monkeypatch, capsys):
    """The script end to end on a synthetic play folder: video, cameras.npz,
    tracks.parquet in, field_texture.npz (texture, count, filled, shadow
    template and azimuths) out."""
    import importlib.util
    import sys
    from pathlib import Path

    import cv2
    import pandas as pd

    from nfl_gsplat.calibration.cameras_io import constant_track, write_camera_track
    from nfl_gsplat.utils.geometry import CameraIntrinsics, CameraPose

    field = render_field_texture(RES, mow_stripes=False)
    K, R, t = _camera()
    vw = cv2.VideoWriter(str(tmp_path / "sideline.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (W, H))
    if not vw.isOpened():
        pytest.skip("no mp4v encoder in this OpenCV build")
    rows = []
    n = 24
    for i in range(n):
        players = [STILL, (-14.0 + 0.75 * i, -6.0), (-18.0 + 0.75 * i, 12.0), WALKER(i)]
        img, boxes = _render(field, players, K, R, t, noise=2.0, seed=i)
        vw.write(img)
        rows += [{"frame": i, "cam": "sideline", "bbox_x1": b[0], "bbox_y1": b[1], "bbox_x2": b[2],
                  "bbox_y2": b[3]} for b in boxes]
    vw.release()
    if int(cv2.VideoCapture(str(tmp_path / "sideline.mp4")).get(cv2.CAP_PROP_FRAME_COUNT)) < n:
        pytest.skip("no mp4v decoder in this OpenCV build")
    pd.DataFrame(rows).to_parquet(tmp_path / "tracks.parquet", index=False)
    intr = CameraIntrinsics(fx=K[0, 0], fy=K[1, 1], cx=K[0, 2], cy=K[1, 2], width=W, height=H)
    write_camera_track(tmp_path / "cameras.npz", {"sideline": constant_track(intr, CameraPose(R=R, t=t), n)},
                       fps=30.0)
    spec = importlib.util.spec_from_file_location(
        "field_from_footage", Path(__file__).resolve().parents[1] / "scripts" / "05l_field_from_footage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(sys, "argv", ["05l", "--play-dir", str(tmp_path), "--res-m", str(RES), "--stride", "1",
                                      "--cams", "sideline"])
    mod.main()
    out = capsys.readouterr().out
    assert "shadow lobe at azimuth" in out and "holes filled" in out
    z = np.load(tmp_path / "field_texture.npz")
    assert {"texture", "count", "res_m", "filled", "shadow_template", "shadow_azimuths_deg"} <= set(z.files)
    assert z["filled"].any() and z["shadow_template"].any()
    az = z["shadow_azimuths_deg"][0]
    assert abs((az - SHADOW_AZ + 180.0) % 360.0 - 180.0) < 15.0, az
    tex, res = ft.load_texture(tmp_path / "field_texture.npz")
    assert res == RES and tex.shape == field.shape
    rc = _texel(*_offset(-0.5, 1.0))                         # under the still player all play
    assert np.abs(tex[rc].astype(float) - field[rc].astype(float)).max() < 10.0, tex[rc]


def test_fill_box_gaps_holds_a_track_across_missed_detections():
    import pandas as pd

    rows = []
    for f in [0, 1, 2, 10, 11, 60]:                       # missed 3..9 (gap 8), then 12..59 (gap 49)
        rows.append({"frame": f, "cam": "sideline", "track_id": 4, "global_player_id": 7,
                     "bbox_x1": 10.0 + f, "bbox_y1": 20.0, "bbox_x2": 30.0 + f, "bbox_y2": 80.0, "conf": 0.9})
    rows.append({"frame": 5, "cam": "sideline", "track_id": -1, "global_player_id": -1,
                 "bbox_x1": 0.0, "bbox_y1": 0.0, "bbox_x2": 1.0, "bbox_y2": 1.0, "conf": 0.3})
    df = pd.DataFrame(rows)
    out = ft.fill_box_gaps(df, max_gap=32)
    added = out[out["conf"].isna()]
    assert sorted(added["frame"]) == list(range(3, 10))   # the short gap only; the 49-frame one is left
    r = added[added["frame"] == 6].iloc[0]
    assert abs(r["bbox_x1"] - 16.0) < 1e-9 and abs(r["bbox_x2"] - 36.0) < 1e-9
    assert len(ft.fill_box_gaps(df, max_gap=0)) == len(df)
    assert (out["cam"] == "sideline").all()
