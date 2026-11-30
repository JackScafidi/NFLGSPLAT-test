---
type: findings
date: 2026-09-17
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# The snap was never at 300: the live window retracted, the crowd as ruler

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 1 of 8 of one long entry · [after](../placement/2026-09-17-ghosts-from-the-endzone-lead-in-the-join-jump-hold-v54.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

## 2026-09-17 (evening): the snap was never at 300 -- RETRACTION of the live window and the clip end

**The footage, not a ruler, found it (17:20).** Full-frame overlays of both cameras (05q --frames 305
320 340 360 380 400 --cam both, diag/census_v53/) show play 1's formation still SET at sideline
frames 360 and 380 -- linemen crouched, the QB under centre -- and the line firing at 400. The snap is
~393-396, not the 300 that identity.roles.snap_frame wrote into identity_resolved.pkl and that
LIVE_LO, 08x, 07l and every "live window 300-460/483" number in this file inherited. Bodies moving
faster than 0.03 m/frame (1.8 m/s) per frame from the v53 timeline: at most 6 of 22 before 388 (the
man in motion, id 9, from 284; a shifting defence; two gliding fragments), 9-11 at 392-404, 18 of 24
at 416. The snap detector's 0.5 m/s "static" cut sits below the placement's own jitter, so "fewer
than 40 % static for 12 frames" fired 95 frames early.

**What that retracts.** (1) Every "live" ruler since 2026-09-13 ran on a window that was two-thirds
pre-snap: the census 1.19 "live", hops "live 4-5", the KC-at-the-snap deficit (300-344 = KC 9 drawn,
ids 37/38 arrive at 340/345 -- that IS pre-snap, the formation standing 50 frames before the ball
moves; two linemen missing from a set line for 0.8 s). The fixes judged on that window were also
judged on the footage strips, so they stand; their aggregate numbers do not mean what they said.
(2) The play is a PASS: the QB is in the pocket at 480 (endzone 465), the ball is downfield at 520,
the tackle is at ~640 by the 15-yard line, the source clip ends at 647. 08x's "ball carrier =
furthest traveller from his frame-300 position" picked the motion man (19 m, mostly pre-snap) and
"last seen" ended the play at 483 when he ran out of the sideline frame: **v51, v52 and v53 stop at
513, two seconds after the real snap, in the middle of the play.** The 16:49 "v53 delivered (clip to
513)" is withdrawn as a clip; the gait/unwrap/twin content of those renders is unaffected.

**The crowd is the ruler now (scripts/08x_play_end.py, rewritten).** snap = the frame from which at
least 0.4 of the drawn bodies (12+ drawn) move faster than 0.03 m/frame for 6 frames, less 4 (the
line fires a few frames after the ball moves); dead = that share under 0.4 for 30 frames from snap+60,
else the clip's end (NFL Pro cuts the All-22 at the whistle: the share never falls below 0.57 to the
last frame here). Play 1: snap 393, dead 660 (clip end), clip from 213 (START_BEFORE 180 = 3 s of
formation and motion). --carrier ID keeps the old stop rule for a named id; --end/--snap override.
07l's --lo/--hi now default to play_end.json's snap/end; 05k honours a "start". tests/test_play_end.py
(5). identity.roles.snap_frame is left as is (08n's pre-snap window [snap-130, snap-30] lands on
the same set formation either way on play 1) -- but it is wrong and must not be trusted on another
play; the 08x detector is the one to reuse. Memory: snap-frame-check-on-footage.md.
