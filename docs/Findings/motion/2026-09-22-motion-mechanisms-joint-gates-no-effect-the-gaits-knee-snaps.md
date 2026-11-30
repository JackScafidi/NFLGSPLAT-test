---
type: findings
date: 2026-09-22
subject: motion
play: play 1 unless it says otherwise
---

# Motion mechanisms: joint gates no effect, the gait's knee snaps, gear

Moved word for word. [Motion and smoothness](../motion.md) · part 2 of 14 of one long entry · [before](../render-and-viewer/2026-09-22-the-users-reports-first-person-view-the-receiver-whose-models.md) · [after](2026-09-22-the-gates-verdict-and-the-blends-cost.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**Motion, mechanism 1 -- the confidence-gated joints (built, measured, NO effect):** timeline.gate_low_confidence SLERPs a
rotation across keyframes whose driving keypoint (elbow for the shoulder, wrist for the elbow, knee for the hip, ankle
for the knee) scores under CONF_GATE_MIN 0.3 in runs up to CONF_GATE_MAX_RUN 30 frames; play_timeline.keypoint_confidence
builds the per-row confidence from keypoints_2d.parquet and every knob is passed at call time. The first arm was a
no-op: the loader filtered the keypoints on the refit's cam, which is "fused", not "sideline" -- 0 records, identical
arms (the log's count line is the tell; probe-monkeypatch memory, 3rd case). Wired (both cameras, best per keypoint):
15,261 (frame, id) records, 1,956 keyframe-joints slerped -- and 09d unmoved: jerk 57 -> 57, sideways R arm 11.0 -> 11.1 %,
L arm 5.7 -> 5.9 %, legs identical; 07l joint jitter p50 0.0231 -> 0.0229, skating 0.725 -> 0.727. The sideways bends
are not where the keypoints are unseen (or the SLERP lands in the same plane). Stays in the code, default to be set 0
unless a CONF_GATE_MIN 0.5 arm moves something.

**Motion, mechanism 2 -- the knee snaps are the GAIT's:** the same play exported with --gait off: leg jerk events 50 -> 2
(arms 7 either way). A synthetic run found one mechanism (constant speed: knee jerk max 16; speed flickering +-0.006
about RUN_M: 49, 10 of 58 samples over 25) and hysteresis + a minimum run (gait.on_flags, OFF_SHARE 0.75 / MIN_RUN 12)
fixed it there (49 -> 22) -- but on the PLAY it LOST: leg jerk 50 -> 51 and the legs bent sideways on 11.8 % of frames
against 7.9 % (the 3.6 m/s off-threshold re-admits the jogging band, where men shuffle and the gait's legs swing in the
motion plane across the body). Defaults reverted to the plain threshold (1.0 / 1); the code stays for the synthetic case.
The play's own mechanism, read off joints_v96a: 41 of the 50 leg events sit within 8 frames of a 4.8 m/s crossing --
the gait's switch-on / switch-off ramp (6 frames, linear, from the fit's legs to the gait's phase-zero legs). Arms in
flight: BLEND 16 linear, BLEND 16 smoothstep (gait.BLEND_SHAPE "smooth", C1 at both ends), BLEND 6 smoothstep.

**Gear (built, unit-tested, one close render checked from behind):** uniform.regions now carves a collar (jersey top,
front and sides), sleeve cuffs (the 7 cm of jersey before the elbow) and a pant stripe (the outer seam: |x| > 0.13 m,
|z| < 0.045 m) out of the jersey/pants, and Kit carries their colours plus the cleats (KC white collar/cuffs, red stripe
and cleats; BAL purple trim, black cleats); helmet.facemask_mask + wear_facemask push the lower front of the face 3 cm
proud of the shell in the team's cage colour (KC white, BAL black), applied by 05k under --helmets; --pads (existing,
shoulders out 3.5 cm and up 2 cm) goes into the v96 launch. Frontal check render pending.

**Mechanism 2 resolved -- the gait's blend (2026-09-22 ~16:30):** the first BLEND arm measured two identical arms because
gait_sequence bound BLEND as a default argument (probe-monkeypatch memory, 4th case; every gait knob is read at call time
now, with a monkeypatch test that the output changes). Wired, on play 1 v96 (09d, live play, gate off): BLEND 6 -> 57
jerk events (legs 50); BLEND 16 -> 11 (legs 4); BLEND 30 -> 11 (legs 4); BLEND 16 smoothstep -> 13. Sideways legs fell
with it (L 7.9 -> 7.0 %, R 5.0 -> 3.5 %); the 7 arm events are the fit's (the throw, 80 at 532; 84 at 430; 15 at 484).
BLEND 16 is the default (30 buys nothing and is 0.5 s of half-gait per edge). The synthetic flicker case is cured by 16
alone too (49 -> 18), so OFF_SHARE / MIN_RUN stay at the plain threshold. 07l's skating ratio with BLEND 16 pending.
