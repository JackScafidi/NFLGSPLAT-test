---
type: findings
date: 2026-09-16
subject: pose
play: play 1 unless it says otherwise
---

# Torso bounds, keyframe turns and the v49 recipe; spine box 20 denied

Moved word for word. [Pose](../pose.md) · part 20 of 32 of one long entry · [before](../rulers/2026-09-16-footage-review-of-v44.md) · [after](../motion/2026-09-16-the-smoothers-break-at-a-half-turn-the-unwrap-adopted.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Torso bounds on top of temporal 3.0, at the timeline's placement, eight worst ids (2026-09-16 17:05):**
tw3 alone jitter p90 0.079 / endzone 19.9-29.7 / sideline 9.9-24.0; tw3 + hard torso 0.055 / 19.8-30.8 /
10.0-23.2, root unchanged, collars past 40 deg 12.4 % -> 0.1 % on the raw records. FINAL RECIPE:
`--two-view --endzone-weight 0.3 --temporal-weight 3.0 --hard-torso`; the whole play is being refitted
with it (poses_refit.json.pre_final = the v47 cache before). Render v45 (in flight) = the v47 cache +
id 82 re-teamed + the rider rule (162 gone) + the orientation Gaussian; v46 will carry the refit.
Review both with strips before any claim. Strip of id 82 after 08w (frames 220-276): drawn red over
the Chiefs lineman he is, keypoints matching where the detector sees him, the stance held through the
pile -- affirmed on the footage.

**Keyframe turns -- the ruler for the in-between-frame swing (2026-09-16 17:20).** Per joint, the
rotation between ADJACENT keyframes (stride 2) on the live play (scratch probe_keyframe_swings.py):
shipped cache p50 1.3 deg / p90 8.8 / p99 27.4, over 45 deg 0.25 % (id 9 carries 37 of them: elbows,
shoulders); the final-recipe partial cache (tw 3.0 + hard torso, eight worst ids) p50 0.4 / p90 2.5 /
p99 10.5, over 45 deg 0.03 %, over 90 none. A real joint turns at most ~20 deg in two frames, so the
shipped tail was fits disagreeing frame to frame, not motion; the recipe removes the cause of the
SLERP swing rather than guarding the interpolation. Whole play with the recipe (16:47, 2244
two-view frames at sideline 2.9 / endzone 12.4 px, joint speed p90 3.05 -> 2.04 m/s): p50 0.7 /
p90 4.9 / p99 14.4, over 45 deg 0.03 % -- the partial result holds across all 35 ids.

**v49 = the final recipe on the whole play + 08w + the rider rule (2026-09-16 17:00).** Against v48:

    live steps > 0.25    11 -> 7      whole clip 154 -> 141, none over 0.6
    root jitter live     p90 0.0128 -> 0.0119, p99 0.081 -> 0.062
    joints (live)        p50 0.013 -> 0.011, p90 0.058 -> 0.035, p99 0.27 -> 0.11; speed p90 0.121 -> 0.091
    hinges               0 / 0
    census               live 1.65 -> 1.50, whole clip 2.88 -> 2.51

The rider rule took ten short fragments across the clip (24, 29, 32, 59, 60, 72, 158, 162, 163, 194; 177
body-frames) and the census improved at both windows with them gone: they were copies. Render v46 =
this cache (chained behind v45). Cross-view scorer and the flail / torso rulers on the same cache are
the last gate before Mono2DConfig's defaults move to temporal 3.0 + hard torso. Flail / torso rulers on
it: flailing 5.5 -> 3.0 % of standing body-frames, a collar past 40 deg 1302 -> 0 frames, the spine
past 90 deg 1349 -> 1062 (the +-30 deg box lets a segment reach 52; a 20 deg box is being measured on
the worst ids, with the bent linemen's strips as the check that real crouches survive).

**Strips under the recipe (2026-09-16 17:25; cache = temporal 3.0 + torso, spine box 20 on the worst ids).**
Runner id 9 (340-354): the drawn arms follow the pumping keypoints in all eight frames, legs on theirs --
the v44 held-out arms are gone ON THE FOOTAGE, not only on the rulers. Bent linemen 13 (400-414) and 4
(360-374): the crouch survives the 20 deg spine box exactly as under 30 (the fold is at the hips) and
both track their keypoints. So the tighter spine box costs nothing visible; its numbers: spine total
p90 95 -> 87 deg, max 142 -> 101, past 90 on 11.0 -> 8.2 % of records, +0.2 px on the fit's own
reprojection. Cross-view scorer pending; if it holds, spine_max_deg 20 becomes the default.

**Spine box 20 DENIED by the cross-view scorer (2026-09-16 17:30).** Same six worst ids, scored at the
timeline's placement in both cameras (off-axis hinge share; joint jitter p90; endzone lower joints
p50/p90; sideline limbs p50/p90):

    temporal 3.0 + torso 30 (shipped)   0.9 %   0.0554   19.8 / 30.8   10.0 / 23.2
    + spine box 20                      3.3 %   0.0652   19.9 / 36.8   10.9 / 26.9

Worse on every column: with the spine boxed at 20 the fit fakes the crouch with the hinges (off-axis
0.9 -> 3.3 %) and the legs lie 6 px worse in the endzone. The strips were right that the crouch
survives; the scorer says the rest of the body pays for it. The fit's own +0.2 px understated the cost
by 30x -- the third time the fit's own reprojection has hidden what the other camera sees (memory
corrections-must-beat-what-they-correct, case 10). Mono2DConfig.spine_max_deg stays 30. The spine past
90 deg on 8-11 % of records is left as real crouching until a strip shows one that is not.

**v45 delivered (2026-09-16 17:25):** the pre-snap line crop from the rendered frame 74 (scratch
review_v45/line_30.png) shows every red shirt on the Kansas City side and no white one inside their
line -- id 82 (08w) is red on the footage, affirmed. 720p clip in diag as play_001_v45_hifi_720.mp4.
