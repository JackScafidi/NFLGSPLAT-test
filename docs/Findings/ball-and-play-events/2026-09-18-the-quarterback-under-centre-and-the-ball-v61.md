---
type: findings
date: 2026-09-18
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# The quarterback under centre, and the ball (v61)

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 1 of 8 of one long entry · [after](../cameras-and-sync/2026-09-18-the-end-of-play-slides-are-the-sideline-camera-tail-cameras.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

## 2026-09-18 (morning): the ball, and the quarterback under centre

**User (08:00): "resume on the open items - you can now add in the ball as well - i want to see it
moving as well."**

**The quarterback under centre, drawn (08:40).** He is inside the centre's box in both cameras
until he steps back at the snap, and the sideline then has him 0.8 m behind the centre (id 80 at
377). A set man has not moved: endzone_only_rule.qb_hold holds the offence id whose track starts
within 25 frames before / 15 after the snap, 0.5-2.5 m behind the centre and within 1 m of his
line, at that first point from the clip start (QB_HOLD, on by default). Three things had to be
right: the centre is the lineman nearest the line's MEAN across (08n's y_centre named the guard,
half a metre off); the hold runs AFTER the span rule (else "beyond the span, a sideline body within
1.2 m"); and the dedupe treats the held frames as vouched for (build_timeline ``keep``: an
unanchored body 0.8 m from a detected one is otherwise a duplicate). Pre-snap 213-383: KC 9.64 ->
10.08, KC <= 10 on 132 -> 111 frames, exactly 11/11 32 -> 25 (the frames at 347-392 already had
eleven with the lineman fragments; now twelve -- the pile thread, not this one). 80 drawn 213-511.

**The ball (08:20-09:00).** No detector sees a football at this scale; the ball is placed from the
bodies and two events read off the film. scripts/08y_ball_path.py writes <play-dir>/ball.json:
before the snap at the centre's hand on the turf (0.35 m toward the line, z 0.15); at the snap it
rises over five frames into the hands of the id that steps back (80), travels at chest height with
the passer chain (80 -> 79 by nearest-body continuity; 79 is Mahomes after 511, his "OL" role is a
formation guess), winds up to 2.0 m over the last eight frames; from the release it flies a
ballistic arc (gravity only) from the hand to the receiver's hands (1.4 m) at the catch; then rides
at chest height with the carrier chain (77 -> 71) and drops to the turf when the chain ends or the
carrier's box is on the ground. Play 1 from the footage: release 527 (endzone frames 530/540: arm
forward, then the ball high over the line), catch 583 (sideline 578-586: the receiver has it and
meets 14 at 586). Flight 27.1 m in 0.93 s = 29.3 m/s (65 mph), apex 1.1 m above the chord -- a
laser; the plausibility bar is 30 m/s and 9 m. A first run with --qb 49 chained the passer to a
lineman at the snap (49 only exists from 509): the chain must start with the id that steps back.
render/ball.py draws it as gaussians on a 28 x 17 cm ellipsoid, brown with a lace line, pointed
along its velocity; 05k --ball. v61 launched 09:05 with both.

**A lead-in on another man's spot, inside the gap (09:40).** The span rule's same-body test (a
sideline body within 1.2 m) only ran beyond the 30-frame gap; inside it 37's endzone lead-in
(340-369) stood on the lineman the sideline already draws as 166 (the zoom at 380 had both
skeletons on 76). SAME_BODY_GAP_M = 0.8: inside the gap, a sideline body of another id within 0.8 m
means the sideline has the man. A/B (the QB hold in): 0.6 m missed 37 (0.55 was the smoothed
figure) and cost real frames (pre-snap exactly 11/11 25 -> 11); 0.8 m: 37 drawn from 370 not 340,
pre-snap KC 10.08 -> 9.75 (frames at twelve 35 -> 14, exactly 11/11 25 -> 28), live KC 10.86 -> 10.79,
BAL 10.98 -> 10.97, exactly 11/11 49 -> 59, hops 2, steps 53, pile pairs 15. Ships; v62 carries it.
First look at the ball in v61's early frames (09:50, scratchpad/review_v61/strips/render_ball_f214.png,
render_80_f214.png): a brown ellipsoid on the turf at the centre's hand, mostly hidden behind the
linemen from the follow camera (it sits behind the offence), and the held quarterback stands behind
the centre in his first fitted pose. Review tooling: render_strip.py takes ``--spec ball:START:COUNT:STEP``
(the crop follows the ball's projected position, its z from ball.json).

**v61 delivered (10:25): diag/play_001_v61_hifi_720.mp4 = v60 + the quarterback under centre + the
ball.** Ball strips (scratchpad/review_v61/strips/render_ball_f388/528/576.png): at the centre's
hand 388-392, rising into the quarterback's hands 394-396, then INSIDE his torso 398-402 (placed at
the body's centre); the flight 528-584 crosses the field alone, brown with its lace, apex 2.9 m,
and lands on the receiver at 584; then inside the receiver's torso 586-590. Fix: the carried ball
sits 0.3 m in front of the body along its facing (yaw_of), the release point 0.4 m in front; v62
relaunched with it (the first v62 had loaded the old path and was stopped). The held quarterback
stands behind the centre for the whole pre-snap (render_80_f214.png).
