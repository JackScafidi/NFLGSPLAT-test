---
type: findings
date: 2026-09-23
subject: motion
play: play 1 unless it says otherwise
---

# The foot lock in v101, v102 and v103

Moved word for word. [Motion and smoothness](../motion.md) · part 11 of 14 of one long entry · [before](2026-09-23-the-jogging-band-and-the-foot-locks-first-arm.md) · [after](2026-09-23-the-release-stretch-v104-v105-and-the-foot-locks-final-form.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**v101 rendered (machine clock 09:15): `diag/play_001_v101_*` (hifi, sideline/endzone blends) = v100 tables + the
foot lock (rhythm, strike rule, EDGE 1, RELEASE 6) through with_flag; 07l: 83 stances on 1,037 body-frames of 24 ids;
steps 2 / hops 0 / census 0.16 (unchanged).** Whole-scene check 450 / 500 / 562: bodies on the film's men, no
regression. FILM on the pinned stances (`$S/lock_diff_strip.py`: film | v100 | v101 | diff, zoomed on the man): the
open-field jogger (id 0, BAL 21, turning upfield 566-578) -- v101 keeps the left foot on the "2" numeral through
572-576 as the film does where v100 slid it; the release at 578 stretches the trailing leg a touch long. The ENGAGED
rusher (id 15 driving into his blocker, 458-470) -- v100's long drive stride matched the film, v101 compressed it: a
pushing man's feet DO slide, the stance model is wrong for him. The receiver 74 (542-552, being tackled) -- small leg
changes, undecidable. Also: the strike set depended on the run's start (id 0's R stance at 584-594 found on 395-607,
absent on the whole clip: the earlier-of-two-maxima rule). Fixes: ENGAGED_M 1.0 (no stance struck with an opponent
within a metre; engaged_flags from the timeline's teams) and the higher-of-two-maxima rule. v101 is NOT the best
(the rusher); v102 = the gated lock.
Gated arm (~machine 09:50; ENGAGED_M 1.0 + the higher-of-two-maxima strike rule, strike band rule, EDGE 1 / RELEASE 6):
61 stances / 764 frames on 19 ids (11 stances gated out), foot moved p50 0.17 / p90 0.41 m; band ratio p50 0.71,
planted 22 % (< 0.5 35 %); ankle 7.5 / 21.9 px, knee 6.3 / 15.6; joint jitter p90 0.0718 / p99 0.190 (A 0.0604 /
0.183; ungated 0.0731 / 0.194). Most of the gain kept, the engaged men left to the fit. v102 chain launched (the same
with_flag chain as v101; the gate and the strike rule are module defaults; 05k / 07l pass team_of, commit 6ed9e9a).
Film check next: id 15 (458-470) must now equal v100; id 0 (566-578) as v101; the whole scene at 450 / 500 / 562.

**v102 rendered (machine clock 10:26): `diag/play_001_v102_*`; 07l: 71 stances on 886 body-frames of 23 ids (12 gated
out); steps 2 / hops 0 / census 0.16.** Film: the DB (id 0, 566-578) as v101 (the foot held on the numeral); the
rusher (id 15, 458-470) UNCHANGED from v101 -- the gate missed him: his drawn distance to his blocker (37) is
1.36-1.55 m at 458-470 (the placement holds engaged men apart; at 525-548 they read 0.69-0.89 m and were gated) while
the film's boxes overlap. The ground-distance gate is the wrong instrument for contact; the film's boxes are: a stance
struck while an other-team SIDELINE box overlaps the man's (IoU >= 0.15) is not locked (ENGAGED_IOU), on top of the
distance gate. v102 is NOT the best; v103 = the box gate.
Box gate arm (ENGAGED_IOU 0.15 at the strike frame): 58 stances / 728 frames, planted 21 %, ratio 0.71, ankle 7.4 /
21.9, jitter p90 0.0715 -- and the rusher STILL locked: his strike frame 458 read IoU 0.136 with his blocker (37),
his engaged frames were 459-465 (side by side in the sideline view two men overlap 0.07-0.19 through a block). Fix
(commit after 54a0d05): the gate looks at every frame of the stance and counts touching boxes (ENGAGED_IOU 0.05).
Arm running; v103 after it.
Window box gate arm (ENGAGED_IOU 0.05 on any frame of the stance + ENGAGED_M 1.0; commit 1edd44f): 37 stances / 463
frames on 15 ids (the rusher 15 gated 456-471, the tackled receiver 74 540-553; ids 0 / 28 / 80 free); band ratio
p50 0.72, planted 17 % (A 9 %; ungated 25 %); ankle 6.8 / 20.6 px (A 6.0 / 17.3), knee 6.4 / 15.4; joint jitter
p90 0.0669 (A 0.0604, +11 %) / p99 0.188 (A 0.183). Half the gain of the ungated lock at a third of its cost, and
none of it on engaged men. v103 chain launched (machine ~11:05) with it; the film decides.

**v103 rendered (machine clock 11:34): `diag/play_001_v103_*` = v100 tables + the foot lock (rhythm, strike band rule,
ENGAGED_M 1.0 + ENGAGED_IOU 0.05 on any stance frame, EDGE 1, RELEASE 6). CURRENT BEST, film-checked.** 07l: 45
stances on 557 body-frames of 18 ids; steps 2 / hops 0 / census 0.16. Film (`$S/lock_diff_strip2.py`, film | v100 |
v103 | diff): the rusher 15 (458-470) identical to v100 (the gate holds); the DB 0 (566-578) keeps his left foot on
the numeral through 572-576 as the film does (v100 slid it), the trailing leg a touch long at 578; the linebacker 28
(522-536, a lateral shuffle then the turn) plants the left foot through 528-532 where v100 glided both feet; the
whole scene at 450 / 500 / 562 unchanged. Band rulers (gated arm): planted 9 -> 17 %, ratio 0.76 -> 0.72, ankle
residual 6.0 -> 6.8 px, joint jitter p90 +11 %. Module defaults now MODE "rhythm" + BAND_RULE "strike" (full suite
gate); the chains no longer need with_flag for it. Viewer Version 19 = v103 joints. Open on the lock: the release
stretch at the stance end (a shorter MAX_BACK or an earlier release, measured against the same strips); the
strike-event jitter is a real footfall.
