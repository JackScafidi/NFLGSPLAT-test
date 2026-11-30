---
type: findings
date: 2026-09-18
subject: rulers
play: play 1 unless it says otherwise
---

# The left guard's endzone body, a side-by-side, and the blend ruler

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 7 of 8 of one long entry · [before](../ball-and-play-events/2026-09-18-there-was-no-tackle-v68-to-v71-and-the-aftermath.md) · [after](2026-09-18-the-receiver-at-the-end-what-the-ankle-ruler-measures-the.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**The left guard's endzone body, revived and not adopted (10:40 machine clock).** He was never missing from the
endzone: id 86, endzone-only, at his spot on all 180 pre-snap frames, passes the vouch on 87 of them (82's partial
box blocks 32, 19/37/166/9 the rest) -- and endzone_only_ids leaves the whole id out as a ghost before the vouch
can matter. A revival (the id kept, drawn on its vouched frames only, LINE_VOUCH_REVIVE_MIN 30) draws him on every
frame (KC at ten or fewer 40 -> 4) but the fragments that stood in his slot -- 166 on 19, 204, his own sideline
partial box 82 at 0.55 m, 31 -- now count as extras: exact-eleven 112 -> 103, |KC-11| 0.345 -> 0.433, and the
Baltimore ghost 92 (22 vouched frames) came with it until the 30-frame gate. Opt-in (None). The step that would
make it pay: fold 82 into 86 (one man, the sideline's upper-body box and the endzone's full body).
Folding his sideline fragment (82, within 0.8 m) into the revived 86 on his frames folded 13 body-frames and
moved nothing the right way (exact-eleven 101, |KC-11| 0.444): the extras are 166 on 19, 204 and 31, not 82.
Both revival and fold stay opt-in.

**A side-by-side for the eye (10:55 machine clock).** diag/play_001_v71_vs_footage.mp4: the sideline footage at
the render's frames (213-647, every second frame, 1280x720) on the left, v71 on the right, 218 frames at 29.97.
Time-aligned, not viewpoint-aligned (the render's follow camera sits behind the offence). Built with ffmpeg
(select between(n,213,647) and even offsets, setpts, hstack); diag/play_001_footage_213_647_720.mp4 is the
footage half. Next: a render from the broadcast camera's own solved pose (cameras.npz sideline K/R/t per frame)
so the two halves compare frame for frame.

**The blend ruler (11:40 machine clock).** 05k --view-camera sideline renders the timeline from the broadcast
camera's own solved pose (K/R/t per frame, K scaled to the output), so the render overlays the footage frame for
frame. diag/play_001_v71_sideline_view_720.mp4 (the render), diag/play_001_v71_sideline_sbs.mp4 (footage | render),
diag/play_001_v71_sideline_blend.mp4 (50/50 blend); scratchpad/launch_view_v71.sh builds all three. What the
blend shows that the strips and sheets could not: at the snap (394) every avatar sits on its player and the paint
on the paint; at 533 (after the release) and 583 (the catch) the avatars sit on their players except one red body
near the 30 with no player under it; at 639 the held receiver's avatar stands on empty grass at the far left
(placed 8-9 m inside the sideline he stepped over: the far-field depth of a one-view body under the drifting
camera) while the footage has a white-on-red pile mid-field (184 on 76, a block that ended on the ground, not the
receiver). Every version from here gets the blend; it is the footage-versus-render comparison the user asked for.

**Placement checked against the keypoints through the broadcast camera (12:20 machine clock).** A "feet vs box"
ruler read every body 0.12 box heights too deep and was WRONG: the detector's box bottom lies well below the
shoes, so its ankle line is not bottom minus 0.078 h. Against the keypoint ankles themselves (COCO 15/16, conf
> 0.5, 285 body-frames sampled every 20 frames) the timeline's ground point projects 1.4 px above the keypoint
ankle at the median and the rendered ankle 4.5 px (|dv| p50 5.0, p90 14.1; |du| p50 0.9): the posed feet sit
0.15 m (p50) ahead of the pelvis on the ground, a lean, not a bias. Two-view (fused) bodies read the same as
one-view ones once measured this way. The pelvis-vs-box ruler's 11 px pre-snap was the linemen's crouch.
