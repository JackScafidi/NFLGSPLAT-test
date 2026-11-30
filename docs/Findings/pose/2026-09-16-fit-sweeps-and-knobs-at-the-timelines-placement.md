---
type: findings
date: 2026-09-16
subject: pose
play: play 1 unless it says otherwise
---

# Fit sweeps and knobs at the timeline's placement

Moved word for word. [Pose](../pose.md) · part 18 of 32 of one long entry · [before](../motion/2026-09-16-the-orientation-gets-its-gaussian-post-whistle-steps-have-no.md) · [after](../rulers/2026-09-16-footage-review-of-v44.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Fit sweeps at the timeline's placement, eight worst ids, live window (2026-09-16 03:00).** Endzone
weight (timeline with the median orientation): 0.3 jitter p90 0.204 / endzone 20.0-28.7 / sideline
9.5-20.7; 0.5 0.260 / 16.2-25.9 / 10.3-22.0; 1.0 0.246 / 13.5-23.9 / 11.4-25.6. More endzone buys
endzone reprojection by selling the sideline and adding jitter (its keypoints are noisier); the render
camera sits on the sideline's side, so the sideline is the better proxy for what is seen. 0.3 stays.
CLOSED. Temporal weight (timeline with the orientation Gaussian): 0.3 jitter p90 0.144 / endzone
19.8-28.0 / sideline 9.8-22.2; 1.0 0.095 / 19.9-30.4 / 10.0-22.8; 3.0 0.079, off-axis 2.0 -> 0.5 % /
19.9-29.7 / 10.1-24.0. Minus 45 % of jitter for ~1.8 px at either p90 with the p50s unchanged: the
pull toward the previous frame is the term that holds a limb where the keypoints are noisy.
Candidate default 3.0, to be confirmed on the whole play before it ships.

Session note (2026-09-16 09:30): the machine went quiet ~03:30 with the v44 render at frame 101, the
whole-play temporal-weight-3.0 refit unfinished (poses_refit.json untouched = the v47 cache) and the knob
scorer short of its three new rows. All three relaunched 09:30 (05k resumes from its frames on disk).

**Three fit knobs at the timeline's placement, same recipe (two-view 0.3, bounds, temporal 0.3), eight
worst ids (2026-09-16 09:45).** C baseline: jitter p90 0.144 / endzone lower 19.8-28.0 / sideline limbs
9.8-22.2. `--unseen-temporal-mult 5` (a limb no camera sees holds its pose): 0.114 / 19.8-27.9 / 9.7-21.6
-- 21 % less jitter at no cost on either camera, ADOPT. `--lr-symmetric`: 0.148, off-axis 2.0 -> 5.6 %,
sideline 15.9-35.4, endzone p90 33.3 -- with the hinges boxed the mirrored assignment is not realisable
and the residual picks a bad mix; REJECTED. `--joint-reject-px 15`: 0.140 / 22.7-35.7 / 10.0-22.8 --
drops keypoints the endzone needed; REJECTED. Next: temporal 3.0 + unseen 5 together on the worst ids,
then the whole play with the winner.
