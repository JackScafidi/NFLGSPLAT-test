---
type: findings
date: 2026-09-22
subject: motion
play: play 1 unless it says otherwise
---

# The gate's verdict and the blend's cost

Moved word for word. [Motion and smoothness](../motion.md) · part 3 of 14 of one long entry · [before](2026-09-22-motion-mechanisms-joint-gates-no-effect-the-gaits-knee-snaps.md) · [after](../pipeline-and-versions/2026-09-22-resume-notes-of-22-september-the-chain-never-died.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**The gate's verdict and the blend's cost (~17:00):** CONF_GATE_MIN 0.5 (2,161 keyframe-joints, BLEND 16): arm jerk 7 -> 5,
sideways R arm 11.0 -> 10.8 %, L 7.0 -> 7.0 % -- noise; the gate is OFF by default (CONF_GATE_MAX_RUN 0), code and
loader wiring kept. 07l with BLEND 16: joint jitter p90 0.126 -> 0.066 and p99 1.06 -> 0.20 (the snaps), but the
skating ruler gives back half of what the gait bought: planted share of moving frames 22.6 % -> 6.7 %, ratio p50
0.725 -> 0.822 (the ramp is half-gait time). Arms in flight to keep both: BLEND 6 + MIN_RUN 12 (no brief crossings),
BLEND 10, and BLEND 6 + a sigma-3 Gaussian over the gait's own rows where it is on (gait.GAIT_SMOOTH_SIGMA, new).
Arms measured (~17:30): BLEND 6 + MIN_RUN 12 (no hysteresis) -> 56 events (legs 49), sideways legs 10.9 / 8.0 % -- filling the
off-gaps puts the gait on shufflers, rejected; BLEND 10 -> 22 (legs 15), sideways 7.1 / 4.0 %. The trade is blend
length against skating; the Gaussian-over-the-gait-rows arm (BLEND 6, sigma 3) is the attempt to have both.
BLEND 6 + GAIT_SMOOTH_SIGMA 3 (09d): 7 events, ALL the fit's arms (legs 50 -> 0), sideways legs 6.7 / 4.1 %; 07l skating
for it pending. 07l so far: BLEND 6 planted 22.6 % / jitter p99 1.06; BLEND 10 14 % / 0.26; BLEND 16 6.7 % / 0.20.
BLEND 6 + sigma 3 on 07l: planted 4 % (ratio 0.85), jitter p99 0.13 -- the Gaussian rounds the stance sweep that plants
the foot; REJECTED. Every ramp knob trades jerk against planting, so the next two attack the gap itself: MIN_ON (drop
on-runs shorter than 12 frames, no gap filling) and PHASE_MATCH (start each on-run at the phase whose hip flexions match
the fit's at the switch-on frame; gait.fit_hip_flexion / phase_match).
Gap arms (09d, BLEND 6, gate off, ~18:30): MIN_ON 12 alone -> 17 events (legs 10), sideways legs 7.3 / 5.3 %; PHASE_MATCH
alone -> 48 (legs 41): the hips matched, the knees not, and the fit's legs at a crossing are not gait-like; both -> 21
(legs 14). So the short crossings (nothing but ramp) were most of the play's leg jerk. In flight: 07l skating for
MIN_ON 12; MIN_ON 18; MIN_ON 12 + BLEND 10.
07l for MIN_ON 12 (BLEND 6): planted 14 %, ratio p50 0.89 (worse than 6's 0.725 -- the dropped short runs were planting
frames), jitter p99 0.23. The frontier so far (leg jerk events / planted %): BLEND 6 50 / 22.6; BLEND 10 15 / 14;
MIN_ON 12 10 / 14; BLEND 16 4 / 6.7; sigma 3 0 / 4. Nothing yet moves both the right way.
MIN_ON 18 (BLEND 6) -> 15 events (legs 8), sideways 7.2 / 4.7 %; BLEND 10 + MIN_ON 12 -> 14 (legs 7), 6.9 / 4.5 %, its 07l
skating in flight -- the candidate default if the planted share holds near 14 %.
07l for BLEND 10 + MIN_ON 12: planted 14 %, ratio p50 0.89, jitter p99 0.21 -- DEFAULT (gait.BLEND 10, MIN_ON 12): leg
jerk events 50 -> 7 for 22.6 -> 14 % planted; nothing measured moves both the right way, and the jerk is what the user
sees as odd angles. v96 chain launched (~19:15): v96 tables (snapshotted *.v96) + the gait defaults + the gear
(--pads on, facemask/collar/cuffs/stripe/cleats) + KC names; gate off.
Suite 1280 passed / 3 skipped with the final defaults; gait committed 162c500 (gear 3b9ca6f, gate 2d5e494, gaze d5ec371).
Next unit while v96 renders: scripts/09e_contact_links.py -- a link finder for track deaths/births through contact
(team kit, OCR votes, kinematics, box-overlap history, the other camera), validated on a v95 copy where the 9 -> 77
switch still exists (data/.../play_v95copy).
