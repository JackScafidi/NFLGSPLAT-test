---
type: findings
date: 2026-09-18
subject: rulers
play: play 1 unless it says otherwise
---

# The receiver at the end, what the ankle ruler measures, the endzone blend

> **Corrected later:** the receiver is not 77, and the play is not a touchdown. See [The ball went to the wrong man: receiver 77 and the touchdown retracted](../ball-and-play-events/2026-09-18-the-ball-went-to-the-wrong-man-receiver-77-and-the-touchdown.md).

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 8 of 8 of one long entry · [before](2026-09-18-the-left-guards-endzone-body-a-side-by-side-and-the-blend.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Correction (12:40 machine clock): the receiver scores, he does not step out.** His x at 638 is -45.3 m; the
goal line is at -45.72 (50 yards), and the footage at 640 (diag/tackle/crop640.png) has him 7 m inside the far
sideline beside the goal-line pylons, ball tucked, crossing into the end zone -- the timeline's (x, y) is right
and the "8 m inside the sideline" worry was correct and harmless. The tracker loses him in the end zone (his
track ends at 638, id 185 picks him up at 639); the dead-ball rule read that as the play's end, which it is: a
touchdown. HANDOFF entries above that say "steps out of bounds" mean this. The held body through the tail is a
small lie (he keeps running); the ball stays with him, as it should.

**The ankle ruler through the sideline camera measures depth disagreement, not error (13:00 machine clock).**
A ground point moving along the sideline's line of sight moves up and down the IMAGE (a near-vertical line at
this camera height), so the rendered-ankle-minus-keypoint-ankle row offset is the sideline's blind axis: the
pocket bodies 76 and 211 read 26-33 px because the two-view placement puts them ~1 m from where the sideline's
own ankle ray does, which is the fusion doing its job or not -- this ruler cannot say. An across-ray gate on
the refit placement (place_from_refit max_across_m; opt-in, MAX_REFIT_ACROSS_M None) changes nothing at 0.5 m
and hurts at 0.3 m (13 jumps to 41 px). The depth ruler for the pocket is the ENDZONE camera: a render from
its pose blended with the endzone footage (frames offset -15). Launching that as the second blend.

**The endzone blend's first frame (13:20 machine clock).** diag/ez_blend_214.png (render from the endzone pose
over endzone frame 199): the running back and the quarterback sit on their players, but several linemen's
avatars stand half a body-width beside theirs ACROSS the field -- the axis the sideline camera cannot measure.
ground_positions averages the two cameras' ground points, which halves the sideline's depth error instead of
removing it. Under test: FUSE_AXIS (x from the sideline, y from the endzone on two-view frames), judged by ankle
rulers through BOTH cameras (the endzone's du is the field's y) and the motion rulers.

**The endzone blend (13:50 machine clock).** diag/play_001_v71_endzone_blend.mp4 (render from the endzone pose
over the endzone footage, frames 198-620, i.e. sideline 213-635; diag/play_001_v71_endzone_view_720.mp4 the
render alone; scratchpad/launch_endzone_view.sh vNN builds them). Frames at 3.0/4.45/5.87 s: the avatars sit on
their players to within about half a body-width ACROSS the field; the worst are in the pocket after the throw.
The endzone-camera ankle ruler (rendered ankle vs endzone keypoint ankle, du = the field's y): pre-snap p50 5.4
px / p90 16.7, the play p50 6.7 / p90 57.9. Ranked by id over the play: 212 (-307 px: its endzone rows are
another man's), 170 (p90 190 at 555-567), 206 (114), 198 (-71 p50), 76 (p90 114 at 577-585), 81, 37 (74 at the
snap), 40, 211, 168 -- mispairings on a handful of ids, not a bias (74 alone carries a steady +19 px). Two
blends now bracket the placement: the sideline's for x and counts, the endzone's for y.

**PAUSED (14:00 machine clock, user's request).** Tree clean, everything pushed, suite green, no render running.
Current best: v71 (diag/play_001_v71_hifi_720.mp4; the follow-camera clip), with the review clips
diag/play_001_v71_sideline_blend.mp4 / _sideline_sbs.mp4 / _endzone_blend.mp4. Resume point: a per-frame
MISPAIR veto in the loader after place_from_refit (play_timeline.py ~line 693-703): for every (frame, id) whose
views include the endzone, project ground[f][pid] at ankle height through the endzone camera at f + offset and
compare with that id's endzone ankle keypoints (kdf, cam endzone, already shifted to sideline frames); when |du|
exceeds MISPAIR_PX (try 100, then 60) the endzone rows are another man's -- fall back to side_ground[f][pid] and
drop "endzone" from views[f][pid]. Rulers: scratchpad/probe_mispair_ab.py (endzone ankle ruler p90 57.9 -> ?,
sideline ruler unchanged, steps 11 / hops 0 / census 1.29). Then v72 with both blends. Play 1 only, as ever.
