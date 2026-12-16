"""pose.clip_offset: the vectorised search gives what the old per-pair loop gave, keyed by the global id.

The reference functions below are the loops the module used up to 2026-12 (moving set keyed by the
global id, as the fixed version is), kept here as the ruler for the vectorised code.
"""
import numpy as np
import pandas as pd
import pytest

from nfl_gsplat.calibration.cameras_io import CameraTrack
from nfl_gsplat.errors import CalibrationError
from nfl_gsplat.pose.clip_offset import (
    BOX_MARGIN_FRAC,
    JOINTS,
    MIN_CONF,
    SMOOTH_HALF,
    ground_speeds,
    miss_by_offset,
)


def _rays_ref(K, R, t, uv):
    C = -R.T @ t
    d = (R.T @ np.linalg.solve(K, np.c_[uv, np.ones(len(uv))].T)).T
    return C, d / np.linalg.norm(d, axis=1, keepdims=True)


def _miss_ref(C1, d1, C2, d2):
    w = C1 - C2
    a = np.einsum("ij,ij->i", d1, d1)
    b = np.einsum("ij,ij->i", d1, d2)
    c = np.einsum("ij,ij->i", d2, d2)
    d = d1 @ w
    e = d2 @ w
    den = a * c - b * b
    s = (b * e - c * d) / den
    tt = (a * e - b * d) / den
    return np.linalg.norm((C1 + s[:, None] * d1) - (C2 + tt[:, None] * d2), axis=1)


def ground_speeds_ref(tracks_df, track, *, fps, speed_min, cam="sideline"):
    from nfl_gsplat.pose.place_on_field import ground_point

    side = tracks_df[(tracks_df["cam"] == cam) & (tracks_df["global_player_id"] >= 0)].sort_values(
        ["global_player_id", "frame"])
    moving = set()
    for pid, g in side.groupby("global_player_id"):
        fr = g["frame"].to_numpy(int)
        if len(fr) < 2 * SMOOTH_HALF + 4:
            continue
        xy = np.full((len(fr), 2), np.nan)
        for i, r in enumerate(g.itertuples()):
            f = int(r.frame)
            if f >= len(track.conf) or track.conf[f] <= 0:
                continue
            try:
                xy[i] = ground_point((0.5 * (r.bbox_x1 + r.bbox_x2),
                                      r.bbox_y2 - BOX_MARGIN_FRAC * (r.bbox_y2 - r.bbox_y1)),
                                     track.K[f], track.R[f], track.t[f])[:2]
            except Exception:
                continue
        k = SMOOTH_HALF
        for i in range(k, len(fr) - k):
            if np.isfinite(xy[i + k]).all() and np.isfinite(xy[i - k]).all():
                v = np.linalg.norm(xy[i + k] - xy[i - k]) / max(fr[i + k] - fr[i - k], 1) * fps
                if v >= speed_min:
                    moving.add((int(fr[i]), int(pid)))
    return moving


def miss_by_offset_ref(keypoints, track_a, track_b, moving, offsets, cam_a="sideline", cam_b="endzone"):
    k = keypoints[(keypoints["conf"] >= MIN_CONF) & keypoints["joint"].isin(JOINTS)]
    A = k[k["cam"] == cam_a].set_index(["frame", "global_player_id", "joint"]).sort_index()
    B = k[k["cam"] == cam_b].set_index(["frame", "global_player_id", "joint"]).sort_index()
    ia = set(zip(A.index.get_level_values(0), A.index.get_level_values(1)))
    ib = set(zip(B.index.get_level_values(0), B.index.get_level_values(1)))
    out = {}
    for off in offsets:
        ms = []
        for f, pid in moving:
            fe = f + off
            if (f >= len(track_a.conf) or fe < 0 or fe >= len(track_b.conf) or track_a.conf[f] <= 0
                    or track_b.conf[fe] <= 0):
                continue
            if (f, pid) not in ia or (fe, pid) not in ib:
                continue
            a, b = A.loc[(f, pid)], B.loc[(fe, pid)]
            common = sorted(set(a.index) & set(b.index))
            if len(common) < 2:
                continue
            C1, d1 = _rays_ref(track_a.K[f], track_a.R[f], track_a.t[f], a.loc[common][["x", "y"]].to_numpy(float))
            C2, d2 = _rays_ref(track_b.K[fe], track_b.R[fe], track_b.t[fe], b.loc[common][["x", "y"]].to_numpy(float))
            ms.extend(_miss_ref(C1, d1, C2, d2).tolist())
        out[int(off)] = (float(np.median(ms)) if ms else float("nan"), len(ms))
    return out


def look_at(centre, target):
    centre, target = np.asarray(centre, float), np.asarray(target, float)
    fwd = (target - centre) / np.linalg.norm(target - centre)
    right = np.cross(fwd, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(fwd, right), fwd])


def panning_track(centre, f, T, rng, conf):
    """A camera that pans and zooms a little each frame, so per-frame K/R/t matter."""
    Ks, Rs, ts = [], [], []
    for i in range(T):
        tgt = np.array([-20.0 + 0.1 * i, 2.0 * np.sin(i / 20), 0.0])
        R = look_at(centre, tgt)
        fi = f * (1 + 0.002 * i)
        Ks.append([[fi, 0, 960.0], [0, fi, 540.0], [0, 0, 1]])
        Rs.append(R)
        ts.append(-R @ np.asarray(centre, float))
    return CameraTrack(K=np.array(Ks), R=np.array(Rs), t=np.array(ts), conf=conf, width=1920, height=1080)


def project(tr, f, X):
    p = (tr.K[f] @ (tr.R[f] @ np.asarray(X, float).T + tr.t[f][:, None])).T
    return p[:, :2] / p[:, 2:3]


@pytest.fixture(scope="module")
def scene():
    rng = np.random.default_rng(7)
    T, n_players, true_off = 90, 6, -5
    conf_a = np.ones(T)
    conf_a[40:43] = 0.0                                     # unsolved frames must be skipped on both sides
    conf_b = np.ones(T)
    conf_b[10:12] = 0.0
    ta = panning_track((-3.7, -101.6, 42.5), 9400.0, T, rng, conf_a)
    tb = panning_track((88.0, 0.6, 21.0), 15000.0, T, rng, conf_b)
    kp, boxes = [], []
    for p in range(n_players):
        x0, y0 = rng.uniform(-35, -5), rng.uniform(-15, 15)
        vx, vy = rng.uniform(-0.15, 0.15), rng.uniform(-0.1, 0.1) * (p % 2)
        for f in range(T):
            x, y = x0 + vx * f, y0 + vy * f
            X = np.array([[x, y - 0.2, 0.95], [x, y + 0.2, 0.95], [x, y - 0.2, 1.45], [x, y + 0.2, 1.45]])
            for cam, tr, fo in (("sideline", ta, 0), ("endzone", tb, true_off)):
                fe = f + fo
                if not 0 <= fe < T:
                    continue
                uv = project(tr, fe, X) + rng.normal(0, 1.5, (4, 2))
                for (u, v), j in zip(uv, (11, 12, 5, 6)):
                    if rng.random() < 0.15:                  # some joints missing, so "2+ common" matters
                        continue
                    kp.append({"frame": fe, "cam": cam, "global_player_id": p, "joint": j, "x": u, "y": v,
                               "conf": rng.uniform(0.3, 1.0)})
            foot = project(ta, f, [[x, y, 0.0]])[0] + rng.normal(0, 1.0, 2)
            boxes.append({"frame": f, "cam": "sideline", "track_id": 100 + p, "global_player_id": p,
                          "bbox_x1": foot[0] - 20, "bbox_x2": foot[0] + 20,
                          "bbox_y1": foot[1] - 130, "bbox_y2": foot[1] + 0.078 / 0.922 * 130})
    return ta, tb, pd.DataFrame(kp), pd.DataFrame(boxes)


def test_ground_speeds_match_the_loop(scene):
    ta, _tb, _kdf, tdf = scene
    for speed in (0.5, 3.0, 6.0):
        assert ground_speeds(tdf, ta, fps=59.94, speed_min=speed) == ground_speeds_ref(
            tdf, ta, fps=59.94, speed_min=speed)


def test_miss_by_offset_matches_the_loop(scene):
    ta, tb, kdf, tdf = scene
    moving = ground_speeds(tdf, ta, fps=59.94, speed_min=0.5)
    assert len(moving) > 100
    offs = range(-9, 2)
    fast = miss_by_offset(kdf, ta, tb, moving, offs)
    ref = miss_by_offset_ref(kdf, ta, tb, moving, offs)
    assert list(fast) == list(ref)
    for o in offs:
        assert fast[o][1] == ref[o][1]
        assert fast[o][0] == pytest.approx(ref[o][0], rel=1e-9, abs=1e-12)
    assert min(fast, key=lambda o: fast[o][0]) == -5


def test_moving_set_uses_the_global_id_not_the_track_id(scene):
    ta, _tb, _kdf, tdf = scene
    ids = {pid for _f, pid in ground_speeds(tdf, ta, fps=59.94, speed_min=0.5)}
    assert ids <= set(tdf["global_player_id"]) and not ids & set(tdf["track_id"])


def test_duplicate_keypoint_rows_are_refused(scene):
    ta, tb, kdf, tdf = scene
    moving = ground_speeds(tdf, ta, fps=59.94, speed_min=0.5)
    with pytest.raises(CalibrationError, match="twice"):
        miss_by_offset(pd.concat([kdf, kdf.iloc[:1]]), ta, tb, moving, [0])


def test_tracks_without_a_global_id_are_refused(scene):
    ta, _tb, _kdf, tdf = scene
    with pytest.raises(CalibrationError, match="global_player_id"):
        ground_speeds(tdf.drop(columns="global_player_id"), ta, fps=59.94)
