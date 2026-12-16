"""Foot contacts from the film (pose.contacts, F08): synthetic tracks only."""
from __future__ import annotations

import numpy as np
import pandas as pd

from nfl_gsplat.pose.contacts import (ContactConfig, ankle_plane_tracks, contact_segments, detect_contacts,
                                      hmm_contacts, planted_share, ray_plane_points, speed_loglik, track_speed)

CFG = ContactConfig()


def _plane(frames, xy, *, pid=1, cam="sideline", foot="L", conf=0.9):
    xy = np.asarray(xy, float)
    return pd.DataFrame({"pid": pid, "frame": list(frames), "cam": cam, "foot": foot,
                         "x": xy[:, 0], "y": xy[:, 1], "conf": conf})


def _still_then_moving(n_still=10, n_move=20, speed=0.12, *, lead=6, noise=0.0, seed=0):
    """A foot swinging in, still for ``n_still`` frames, then swinging away (m per frame)."""
    rng = np.random.default_rng(seed)
    x = []
    pos = 0.0
    for _ in range(lead):
        x.append(pos)
        pos += speed
    for _ in range(n_still):
        x.append(pos)
    for _ in range(n_move):
        pos += speed
        x.append(pos)
    x = np.array(x)
    xy = np.c_[x, np.zeros_like(x)] + rng.normal(0, noise, (len(x), 2))
    return np.arange(len(x)), xy, lead


def test_ray_plane_points_hits_the_plane_point_it_came_from():
    K = np.array([[1000.0, 0, 960], [0, 1000.0, 540], [0, 0, 1]])
    # camera 30 m back from the origin along -y, 10 m up, looking along +y and down
    C = np.array([0.0, -30.0, 10.0])
    look = np.array([0.0, 30.0, -10.0]) / np.linalg.norm([0.0, 30.0, -10.0])
    right = np.cross(look, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(look, right)
    R = np.stack([right, down, look])
    t = -R @ C
    X = np.array([[1.5, 2.0, 0.08], [-3.0, 5.0, 0.08]])
    p = (K @ (R @ X.T + t[:, None])).T
    uv = p[:, :2] / p[:, 2:]
    xy = ray_plane_points(uv, K, R, t, 0.08)
    assert np.allclose(xy, X[:, :2], atol=1e-6)


def test_ankle_plane_tracks_shifts_the_endzone_and_drops_frames_off_the_track():
    K = np.array([[1000.0, 0, 960], [0, 1000.0, 540], [0, 0, 1]])
    R = np.array([[1.0, 0, 0], [0, -1.0, 0], [0, 0, -1.0]])        # looking straight down
    t = -R @ np.array([0.0, 0.0, 20.0])

    class Track:
        def __init__(self, n):
            self.K = np.repeat(K[None], n, 0)
            self.R = np.repeat(R[None], n, 0)
            self.t = np.repeat(t[None], n, 0)
            self.conf = np.ones(n)

    kdf = pd.DataFrame({"cam": ["endzone"] * 3, "global_player_id": [7] * 3, "joint": [15, 16, 15],
                        "frame": [5, 5, 50], "x": [960.0, 1000.0, 960.0], "y": [540.0, 540.0, 540.0],
                        "conf": [0.9, 0.9, 0.9]})
    out = ankle_plane_tracks(kdf, {"endzone": Track(10)}, frame_shift={"endzone": 3})
    assert sorted(out["frame"].unique().tolist()) == [2]                  # 5 - 3; frame 50 is off the track
    assert set(out["foot"]) == {"L", "R"}
    assert np.allclose(out.loc[out["foot"] == "L", ["x", "y"]].to_numpy(), [[0.0, 0.0]], atol=1e-9)


def test_track_speed_central_difference_and_gaps():
    f = np.array([0, 1, 2, 3, 4, 6])
    xy = np.c_[np.arange(6) * 0.1, np.zeros(6)]
    v = track_speed(f, xy, half_window=2)
    assert np.isnan(v[0])                                                 # no neighbour before
    assert np.isclose(v[2], 0.1)                                          # frames 0 and 4
    assert np.isclose(v[1], 0.1)                                          # falls back to +-1


def test_speed_loglik_prefers_contact_for_a_still_foot_and_swing_for_a_fast_one():
    c, s = speed_loglik(np.array([0.0, 0.25]), np.array([0.1, 0.1]), CFG)
    assert c[0] > s[0]
    assert s[1] > c[1]


def test_a_foot_still_for_ten_frames_gives_one_contact_of_about_ten_frames():
    frames, xy, lead = _still_then_moving(n_still=10)
    plane = _plane(frames, xy)
    body = {1: {int(f): (0.06 * f, 0.0) for f in frames}}
    out = detect_contacts(plane, body_xy=body, cfg=CFG)
    left = out[out["foot"] == "L"].sort_values("frame")
    segs = contact_segments(left["frame"].to_numpy(), left["contact"].to_numpy())
    assert len(segs) == 1
    a, b = segs[0]
    assert abs((b - a + 1) - 10) <= 2
    assert abs(a - lead) <= 2


def test_noisy_speeds_do_not_flicker_the_state():
    frames, xy, lead = _still_then_moving(n_still=12, n_move=30, noise=0.012, seed=3)
    plane = _plane(frames, xy)
    body = {1: {int(f): (0.06 * f, 0.0) for f in frames}}
    out = detect_contacts(plane, body_xy=body, cfg=CFG)
    left = out[out["foot"] == "L"].sort_values("frame")
    segs = contact_segments(left["frame"].to_numpy(), left["contact"].to_numpy())
    assert len(segs) == 1
    assert all(b - a + 1 >= CFG.min_contact for a, b in segs)


def test_one_spike_does_not_break_a_contact():
    frames, xy, lead = _still_then_moving(n_still=14)
    xy = xy.copy()
    xy[lead + 7] += [0.6, 0.0]                                            # a one-frame keypoint jump
    out = detect_contacts(_plane(frames, xy), body_xy={1: {int(f): (0.06 * f, 0.0) for f in frames}})
    left = out[out["foot"] == "L"].sort_values("frame")
    segs = contact_segments(left["frame"].to_numpy(), left["contact"].to_numpy())
    assert len(segs) == 1


def test_a_short_occlusion_is_bridged():
    frames, xy, lead = _still_then_moving(n_still=14)
    keep = np.ones(len(frames), bool)
    keep[lead + 5: lead + 8] = False                                     # three frames unseen mid-contact
    out = detect_contacts(_plane(frames[keep], xy[keep]),
                          body_xy={1: {int(f): (0.06 * f, 0.0) for f in frames}})
    left = out[out["foot"] == "L"].sort_values("frame")
    assert set(range(lead + 5, lead + 8)) <= set(left["frame"])
    assert left.set_index("frame").loc[lead + 6, "contact"]
    assert left.set_index("frame").loc[lead + 6, "n_obs"] == 0


def test_two_cameras_agreeing_beat_one_noisy_camera():
    frames, xy, lead = _still_then_moving(n_still=10)
    rng = np.random.default_rng(1)
    plane = pd.concat([_plane(frames, xy + rng.normal(0, 0.02, xy.shape), cam="sideline"),
                       _plane(frames, xy + rng.normal(0, 0.02, xy.shape), cam="endzone")])
    out = detect_contacts(plane, body_xy={1: {int(f): (0.06 * f, 0.0) for f in frames}})
    left = out[out["foot"] == "L"].sort_values("frame")
    mid = left.set_index("frame").loc[lead + 3: lead + 7, "p_contact"]
    assert (mid > 0.9).all()
    assert (left.set_index("frame").loc[lead + 3: lead + 7, "n_obs"] == 2).all()


def test_heights_alone_decide_when_there_is_no_speed():
    T = 30
    h = np.full(T, 0.30)
    h[10:20] = 0.08
    llc, lls = np.zeros(T), np.zeros(T)
    from nfl_gsplat.pose.contacts import height_loglik
    a, b = height_loglik(h, CFG)
    p, c = hmm_contacts(llc + a, lls + b, CFG)
    segs = contact_segments(np.arange(T), c)
    assert segs == [(10, 19)]
    assert p[15] > 0.95 and p[3] < 0.05


def test_minimum_durations_hold():
    T = 40
    llc = np.zeros(T)
    lls = np.zeros(T)
    llc[20] = 50.0                                                       # one frame that screams contact
    lls[:20] = 5.0
    lls[21:] = 5.0
    _p, c = hmm_contacts(llc, lls, CFG)
    for a, b in contact_segments(np.arange(T), c):
        assert b - a + 1 >= CFG.min_contact


def test_planted_share():
    contacts = pd.DataFrame({"pid": [1, 1, 1, 1], "frame": [0, 1, 1, 2], "foot": ["L", "L", "R", "R"],
                             "p_contact": [0.9, 0.9, 0.2, 0.2], "contact": [True, True, False, False],
                             "n_obs": [1, 1, 1, 1]})
    speed = {1: {0: 0.1, 1: 0.1, 2: 0.1, 3: 0.01}}
    assert np.isclose(planted_share(contacts, speed), 2 / 3)


def test_foot_contacts_script_names_the_stage_that_makes_cameras_npz(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "05w_foot_contacts.py"
    r = subprocess.run([sys.executable, str(script), "--play-dir", str(tmp_path), "--offset", "0"],
                       capture_output=True, text=True)
    assert r.returncode != 0
    assert "SetupError" in r.stderr and "cameras.npz not found" in r.stderr and "08b_export_play_dir" in r.stderr, r.stderr[-600:]
