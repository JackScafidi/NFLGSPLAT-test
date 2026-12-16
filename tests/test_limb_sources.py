"""What drew each limb (render.timeline limb labels, fix chunk F10)."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from nfl_gsplat.render import timeline as tlm
from nfl_gsplat.render.timeline import PlayerState, Timeline


def state(pid=1, source="fused", xy=(0.0, 0.0)):
    return PlayerState(pid=pid, xy=np.array(xy, float), body_pose=np.zeros((21, 3)),
                       global_orient=np.array([np.pi / 2, 0.0, 0.0]), betas=np.zeros(10), source=source)


def test_unlabelled_bodies_are_fitted_held_or_default():
    assert set(tlm.limb_sources(state()).values()) == {"fitted"}
    assert set(tlm.limb_sources(state(), held=True).values()) == {"held"}
    assert set(tlm.limb_sources(state(source="default"), held=True).values()) == {"default"}
    assert set(tlm.limb_sources(state()).keys()) == {"legs", "arms", "torso"}


def test_the_groups_cover_every_body_pose_row_once():
    rows = sorted(r for g in tlm.LIMB_ROWS.values() for r in g)
    assert rows == list(range(21))


def test_mark_changed_labels_only_the_changed_groups_and_never_shares_labels():
    s = state()
    before = s.body_pose.copy()
    s.body_pose = before.copy()
    s.body_pose[3, 0] = 0.6                                   # left knee
    copy = dataclasses.replace(s)
    tlm.mark_changed(s, before, "gait")
    assert tlm.limb_sources(s) == {"legs": "gait", "arms": "fitted", "torso": "fitted"}
    assert tlm.limb_sources(copy) == {"legs": "fitted", "arms": "fitted", "torso": "fitted"}
    s2 = dataclasses.replace(s, body_pose=s.body_pose.copy())
    b2 = s2.body_pose.copy()
    s2.body_pose[17, 1] = 0.5                                 # left elbow
    tlm.mark_changed(s2, b2, "rule")
    assert tlm.limb_sources(s2) == {"legs": "gait", "arms": "rule", "torso": "fitted"}
    assert tlm.limb_sources(s)["arms"] == "fitted"            # the original keeps its own labels
    with pytest.raises(ValueError):
        tlm.mark_changed(s, before, "guess")


def test_label_changed_counts_and_labels_a_stage():
    tl = Timeline(frames=[0, 1])
    tl.states = {0: [state(1), state(2)], 1: [state(1), state(2)]}
    snap = tlm.pose_snapshot(tl)
    tl.states[1][0].body_pose[0, 0] = -0.4                    # id 1's left hip on frame 1
    assert tlm.label_changed(tl, snap, "rule") == 1
    assert tlm.limb_sources(tl.states[1][0])["legs"] == "rule"
    assert tlm.limb_sources(tl.states[0][0])["legs"] == "fitted"
    assert tlm.limb_sources(tl.states[1][1])["legs"] == "fitted"


def test_the_gait_stage_is_labelled_where_it_drew_legs():
    from nfl_gsplat.render.gait import RUN_M, gait_timeline

    n = 40
    tl = Timeline(frames=list(range(n)))
    v = 2.0 * RUN_M                                           # well above the gait's speed
    tl.states = {f: [state(5, xy=(0.0, -v * f)), state(6, xy=(10.0, 0.0))] for f in range(n)}
    snap = tlm.pose_snapshot(tl)
    reps = gait_timeline(tl)
    tlm.label_changed(tl, snap, "gait")
    assert reps[5]["on"] > 0 and reps[6]["on"] == 0
    legs5 = [tlm.limb_sources(tl.states[f][0])["legs"] for f in range(n)]
    assert legs5.count("gait") >= reps[5]["on"] // 2
    assert all(tlm.limb_sources(tl.states[f][1])["legs"] == "fitted" for f in range(n))
    assert all(tlm.limb_sources(tl.states[f][0])["torso"] == "fitted" for f in range(n))
