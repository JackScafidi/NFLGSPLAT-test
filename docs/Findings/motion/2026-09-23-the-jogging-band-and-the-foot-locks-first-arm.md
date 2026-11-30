---
type: findings
date: 2026-09-23
subject: motion
play: play 1 unless it says otherwise
---

# The jogging band, and the foot lock's first arm

Moved word for word. [Motion and smoothness](../motion.md) · part 10 of 14 of one long entry · [before](../placement/2026-09-23-placement-re-tuned-on-the-corrected-endzone-camera-closed-no.md) · [after](2026-09-23-the-foot-lock-in-v101-v102-and-v103.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**The jogging band (2.5-4.8 m/s), measured 2026-09-23 ~11:30 (v100 as rendered, 395-607).** 39 % of the play's
body-frames (1,845 of 4,682; > 4.8 m/s 24 %, < 1 m/s 10 %). As rendered (gait above 4.8): the slower ankle moves at
0.76 of the pelvis, planted (< 0.3) 9 %, (< 0.5) 26 % on 1,798 band body-frames. The sideline leg KEYPOINTS cycle on
every jogger (the left-minus-right ankle x: std 20-40 px, autocorrelation periods 24-37 frames = 1.6-2.5 Hz on ids 0,
74, 80, 30, 7), and the FIT follows them: band ankle residual p50 6.0 / p90 17.6 px, knee 6.2 / 15.0; the fitted
ankle's sweep about the hip 13.9 px std against the keypoints' 15.1, correlation 0.85-0.99 per id. So the fit is
not the skate. A strike-window probe (strikes = maxima of the hip flexion in the motion plane, stance = 0.45 of the
cycle): 41 windows on 19 ids, pelvis travel per stance 0.47 m, the ankle's world skate 0.53 m, sweep/travel 0.35 --
the sweep is a SINUSOID (a foot planted for an instant per cycle) where a stance is flat for 40 % of it. Remedy
built (`render/foot_lock.py` rhythm mode, commit 98f7a45, opt-in): the fit's own strikes, the ankle pinned at its
strike point for DUTY 0.40 of the cycle, the leg re-solved by the numpy-FK solve_leg, eased over 3 frames, released
0.45 m behind the hip. A/B running (`$S/jog_ab.py`): band planted share / ratio, the leg keypoint residual (must stay
near 6 px), joint jitter, then the film. The old dips mode's "no effect" (09-16) was the sprint band, where the legs
do not cycle; the gait owns that band now.

**Foot lock A/B, first arm (2026-09-23 ~12:00, `$S/jog_ab.py`, v100 as rendered, band 2.5-4.8 m/s = 1,798 body-frames
on 395-607).** A (as drawn): slower-ankle/pelvis ratio p50 0.76, planted (< 0.3) 9 %, (< 0.5) 26 %; band ankle
residual vs the sideline keypoints p50 6.0 / p90 17.3 px, knee 6.2 / 15.0; joint jitter p50 0.0170 / p90 0.0604 /
p99 0.183. B (rhythm lock, defaults: DUTY 0.40, EDGE 3, MAX_BACK 0.45, BAND_RULE window): 39 stances on 263 frames
of 16 ids, the foot moved p50 0.12 m / p90 0.31, solver miss p90 1 mm; ratio p50 0.75, planted 15 % (< 0.5 29 %);
ankle 6.6 / 19.3 px, knee 6.3 / 15.1; jitter p90 0.0688 / p99 0.192. A gain where it acts, at +0.6 px p50 on the
ankles and +14 % joint jitter p90 -- but it acts on 15 % of the band. Funnel (`$S/lock_funnel.py`): 376 strikes,
374 windows, 171 dropped for a frame at the gait's speed, 159 for a frame under 2.5 m/s, 39 kept, and the release
(0.45 m behind the hip) trimmed 271 of the kept 534 frames. BAND_RULE "strike" added (the strike in the band, no
frame at the gait's speed; a man slowing through 2.5 mid-stance still plants); two arms running: strike, and strike
with MAX_BACK 0.35.
Strike-rule arms (~12:40): BAND_RULE strike -- 72 stances / 518 frames on 20 ids, foot moved p50 0.11 / p90 0.32 m;
band ratio p50 0.72, planted 18 % (< 0.5 32 %); ankle 6.7 / 19.4 px, knee 6.3 / 15.2; joint jitter p90 0.0765 (+27 %
on A's 0.0604), p99 0.215. Strike + MAX_BACK 0.35 -- 69 / 435 frames; planted 16 %; ankle 6.5 / 19.0; jitter p90
0.0728. The planting gain is real and the keypoints hold (+0.5-0.7 px), the JITTER is the cost: on the frame after a
stance the foot jumped from its pin to the fit's mid-swing ankle (0.3 m in a frame). RELEASE 6 built (commit 64553b9:
the target eased from the pin back to the fitted ankle over six frames, smoothstep; EDGE 1); arm running.
Release arm (~13:05, strike + RELEASE 6, EDGE 1): 72 stances, 907 frames touched (stance + release) on 20 ids, foot
moved p50 0.16 / p90 0.43 m; band ratio p50 0.67 (A 0.76), planted 25 % (A 9 %; < 0.5 37 % vs 26 %); ankle 7.4 /
22.0 px (A 6.0 / 17.3), knee 6.3 / 15.8; joint jitter p90 0.0731 (A 0.0604, the snap arm 0.0765), p99 0.194 (A
0.183). The planting nearly triples; the ankle residual grows by the skate it removes (a pinned foot against a
sliding keypoint, 0.16 m = 13 px at the stance's end); the jitter is not the end snap alone -- a warm-started leg
solve (the previous locked frame's solution as the start, the pull still toward the fit) is next, with a probe
bucketing the jitter by role (strike / stance / end / release / untouched).
Warm start (commit aedf15a): NO EFFECT on the play (jitter p90 0.07315 = 0.07315): the solve was not hopping. The
jitter-by-role probe (`$S/jitter_where.py`, locked-leg joints, p50 / p90): stance interior 0.0103 / 0.0295 against
A's 0.0104 / 0.0237 -- the pinned stance is smooth; STRIKE 0.033 / 0.123 (A 0.0118 / 0.0315) and RELEASE 0.0397 /
0.1018 (A 0.0097 / 0.0241) carry it: the foot stops dead at the strike (from the fit's swing at ~0.1 m/frame) and
must catch the fit's swinging ankle over six frames after. A footfall is abrupt in life too; the release catch-up is
ours. Arms running: EDGE 3 + RELEASE 12, EDGE 2 + RELEASE 10 (strike rule). The film decides after.
Easing arms (~13:50): EDGE 3 + RELEASE 12 -- 1,225 frames touched, planted 18 %, ankle 8.0 / 24.6, jitter p90 0.0875,
p99 0.443; EDGE 2 + RELEASE 10 -- 1,129 frames, planted 22 %, ankle 7.9 / 23.8, jitter p90 0.0925, p99 0.430. Both
LOSE to EDGE 1 + RELEASE 6 on every ruler: a long release chases the fit's ankle into its next swing and the catch-up
is violent (p99 doubles); the in-ramp only lets the foot slide. Default arm stands (planted 25 %, ankle 7.4 / 22.0,
jitter p90 0.0731 / p99 0.194). v101 chain launched (~13:55) with the lock on through with_flag (MODE rhythm, BAND_RULE
strike; EDGE 1, RELEASE 6): 08y, 08x, dump, 07l, hifi, both blends. Film check next on stride-2 strips through one
stance per jogger (`$S/jog_strip.py`): id 15 R 458-470, id 0 R 584-594 / L 567-575, id 80 L 465-477, id 28 L 525-534.
