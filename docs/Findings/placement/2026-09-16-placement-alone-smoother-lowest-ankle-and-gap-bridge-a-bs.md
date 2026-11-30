---
type: findings
date: 2026-09-16
subject: placement
play: play 1 unless it says otherwise
---

# Placement alone, smoother, lowest-ankle and gap-bridge A/Bs

> **Corrected later:** the pelvis-offset table, bias-against-scatter and lowest-ankle endzone columns are invalid. See [Hip triangulation, retracted: the endzone side was half a second off](../rulers/2026-09-16-hip-triangulation-retracted-the-endzone-side-was-half-a-second.md).

Moved word for word. [Placement on the field](../placement.md) · part 24 of 32 of one long entry · [before](../motion/2026-09-16-v51-the-orphan-rule-id-40-and-the-four-live-hops.md) · [after](../rulers/2026-09-16-hip-triangulation-retracted-the-endzone-side-was-half-a-second.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

Placement alone (19:10, scratch probe_pelvis_offset: the drawn pelvis against the keypoints' hip
centre, px, drawn minus keypoints): id 40 in the ENDZONE is 70-78 px ABOVE his own hips on every
endzone-only frame 374-396 (further along that camera's depth) and still 34-38 px above, 55 px left,
on the two-view frames 398-400 -- the depth snap inherits it. Id 37 (two-view, the hop at 376/377):
endzone dx jumps 32 -> 67 px across the image between 376 and 377 while the sideline dy goes 20 -> 12
-- the body moved ~0.7 m along the sideline's depth in one frame: the depth snap changing its answer.
Id 74: endzone 45-50 px BELOW his hips (nearer the endzone camera) and 66 px right on 414-417, the
sideline 12 px below on 421-424. Id 17 (in the line, both cameras): 2-6 px, fine.

So the endzone-derived depth is off by ~1-2 m in both directions on running and piled men, and the
depth snap carries it onto the sideline's ray. Mechanism hypothesis: the endzone ground point is
the ANKLE keypoints' ray met with the ankle plane (ankle_ground, z = ANKLE_Z_M). That camera sits
low behind the goal line (~6 deg elevation at 88 m), so a foot lifted 0.4 m in a stride puts its
ground point ~3 m too deep, and a foot in a pile the other way; the sideline at ~24 deg is four
times less sensitive. The HIPS sit at ~0.95 m running or standing -- a 0.1 m spread -- so an
endzone ground point from the hip centre met with the hip plane would err ~1 m at worst instead of
3. Test: endzone target points from the hips (z = HIP_Z_M) instead of the ankles, everything else
unchanged; rulers = the endzone pelvis offset over every frame with endzone hips (p50/p90, the
population ruler of this defect), the sideline pelvis offset (must not move), live hops, census,
root jitter.

Smoother A/B (19:15, scratch probe_seen_offset_ab): with timeline.smooth_xy replaced by the identity
the bins barely move (0-2 frames: p50 10.1 -> 9.3, p90 22.7 -> 21.3; never-unseen 4.6 -> 4.7) while
root jitter live p90 goes 0.012 -> 0.043 and live hops 4 -> 67. The smoother is NOT what carries
the offset -- the ground points beside an unseen stretch are already off before smoothing, which
is what the endzone-depth hypothesis predicts (a two-view frame beside an endzone-only stretch
takes its depth from the same endzone foot point). DENIED; the smoother stays.

Lowest-ankle foot point A/B (19:25, scratch probe_lowest_ankle; the defect's own ruler = the drawn
pelvis against the endzone keypoint hips over every live frame that has them, n 1889): shipped mean of
both ankles |d| p50/p90 43.4/121.6 px; lowest ankle for the endzone 43.9/121.6; for both cameras
43.4/121.6 -- NOTHING moves, and census / root jitter get a hair worse (1.50 -> 1.53/1.55, p90 0.0120
-> 0.0126/0.0129). DENIED: the lifted stride foot is not the mechanism. The population number is the
finding: the drawn bodies sit 43 px from their own endzone hips at the median and 122 at p90, against
4.3 / 9.9 in the sideline -- a general endzone misplacement, not a few running men. Next: is it a
BIAS (one direction: the endzone camera itself, or a systematic depth rule) or scatter (per body)?
Vector statistics by views / team / depth band / id running.

Bias vs scatter (19:35, scratch probe_endzone_bias, 1889 live body-frames with endzone hips): the
overall median vector is small (dx -15, dy +6 px) but only 29 % of frames are within 20 px and 47 %
within 40 -- scatter, not one bias. It is structured: by team Baltimore dx -34 / Kansas City -1; by
field position the Baltimore side of the line (x < -26) dx -45 to -50 while the Kansas City side
(-26..-22) is +1 -- a horizontal shift in the endzone image is a y error in the field (the sideline's
DEPTH axis), so bodies on the defence's side stand ~1 m off along the sideline's depth while their
sideline hips match at 4-6 px. Two-view frames (n 1616) carry it (dx -17.5, |d| p50 42.5), so the
depth snap is not curing it there. Per id: 9 is 528 px off in the endzone (its endzone rows are
another man -- a mispair), 74 / 40 / 0 / 7 / 2 at 54-88 px with sideline 3-6 px; 3 / 11 / 5 / 13 / 15
at 8-17 px are fine. Next ruler: triangulate the hip centre on two-view frames (both cameras' hip
keypoints) and compare with the timeline's xy in field metres, by team and band -- if the y
disagreement is the ~1 m, the sideline's depth (foot point + snap) is the mechanism and the
triangulated hips are the fix for paired frames.

Gap bridge A/B (19:35, scratch probe_gap_bridge): bridge 30 (shipped) drawn 3607 live body-frames,
93 unseen by either camera; bridge 10: 3561 / 53, live hops 4 -> 4, steps 5 -> 5, census 1.50 ->
1.32, root jitter p90 0.0120 -> 0.0116; bridge 4: hops 6, steps 12, census 1.36 -- too short. Bridge
10 wins on every ruler measured; the ruler it lacks is POPS (a body vanishing and reappearing),
which no ruler counts yet -- counting them for 30 vs 10 before adopting.

Pops (19:50, scratch probe_pops; an id drawn, absent 1-30 frames, drawn again, live play): bridge 30
= 34, bridge 10 = 32. Not worse on the one ruler it lacked, better on census, jitter and unseen
body-frames, equal on hops and steps: bridge 10 ADOPTED as `timeline.FILL_GAP_FRAMES` (commit
a11555b; the span and anchoring rules keep MAX_GAP_FRAMES 30). Goes into 07l v52 with whatever the
hip A/B decides.
