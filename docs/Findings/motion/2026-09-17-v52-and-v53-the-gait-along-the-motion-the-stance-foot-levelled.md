---
type: findings
date: 2026-09-17
subject: motion
play: play 1 unless it says otherwise
---

# v52 and v53: the gait along the motion, the stance foot levelled

> **Corrected later:** the clip to 513 is withdrawn; the gait work stands. See [The snap was never at 300: the live window retracted, the crowd as ruler](../ball-and-play-events/2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md).

Moved word for word. [Motion and smoothness](../motion.md) · part 3 of 3 of one long entry · [before](2026-09-17-a-gait-for-the-legs-and-v51.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**v52 delivered (16:15): diag/play_001_v52_hifi_720.mp4 = v50 + the gait with the legs along the
motion + the clip ending at 513 (250 rendered frames, 8.3 s; 74 rendered frames after the play left
out).** Strips: the runner at 326-340 strides (334-340 one leg driving back while the other knee
comes up), id 40 at 378-392 strides with a sprinter's trailing leg at 390-392. The clip itself, tiled
every fourth frame from the pile break to the tackle: bodies run, the scene holds, the clip ends
with the pile forming. v53 (+ the levelled stance foot) is rendering. Next check: whether the fast
jog band (4.8-6 m/s) is better served by the fitted legs, which would move RUN_M to 0.1.

Fast-jog band alone (0.08-0.1 m/frame, 96 live frames, 16:40): the fitted legs skate there as at a
sprint (planted 1 %, ratio 0.89) and sit 7.5/15.8 px; the gait plants 17 % at 10.9/21.3 px. Against
the slower band (0.05-0.08: fitted legs plant 9 %, the gait costs 13 px), 0.08 is where the
keypoints stop carrying a stance and the gait starts paying for itself. RUN_M stays 0.08; the
threshold is measured on both sides now.

Arm swing on running bodies (16:50, scratch probe_arm_swing; frames where the gait is on): the
fitted wrists travel 0.4-0.6 m fore-aft per leg cycle (runner 9: 0.41 / 0.57 m, upper-arm flexion
range 16 deg; 6: 0.41 / 0.50; 19: 0.33 / 0.57 at 52 deg) against a sprinter's 0.8-1.0 m and 70-90
deg -- the arms pump at about half amplitude. Not the moonwalk: the fitted arms are on their
keypoints, and replacing them with an animation would trade footage for a guess, the same trade the
jog band lost. Recorded; a lighter temporal weight on the arms of sprinting ids is the fit-side
hypothesis if the video wants more pump.

**v53 delivered (16:49): diag/play_001_v53_hifi_720.mp4 = v52 + the stance foot levelled (250
frames, clip to 513).** The runner at 326-340: the stride with the stance boot flat on the turf; id
6 (a Baltimore back at 340-354, under 4.8 m/s so the fit's legs): a coverage shuffle, bent knees,
natural. v53 is the current best; v50 is the last fitted-legs render for a side-by-side.

Side by side for the video verdict: diag/play_001_v50_vs_v53_run.mp4 (the run, rendered frames
150-250 = timeline 300-500, v50's fitted legs left, v53's gait right, 960x540 each). The standing
directive of 2026-09-05 (play 1 only, no compute on other plays) stands until the user lifts it;
the next play was considered at 17:00 and not started.
