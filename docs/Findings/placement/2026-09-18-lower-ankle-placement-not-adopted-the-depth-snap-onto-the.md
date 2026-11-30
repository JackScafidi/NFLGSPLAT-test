---
type: findings
date: 2026-09-18
subject: placement
play: play 1 unless it says otherwise
---

# Lower-ankle placement not adopted; the depth snap onto the wrong man

> **Corrected later:** the receiver is not 77, and the play is not a touchdown. See [The ball went to the wrong man: receiver 77 and the touchdown retracted](../ball-and-play-events/2026-09-18-the-ball-went-to-the-wrong-man-receiver-77-and-the-touchdown.md).

Moved word for word. [Placement on the field](../placement.md) · part 5 of 8 of one long entry · [before](2026-09-18-the-hidden-linemen-before-the-snap-and-the-pre-snap-hole-fill.md) · [after](../ball-and-play-events/2026-09-18-there-was-no-tackle-v68-to-v71-and-the-aftermath.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Lower-ankle placement: measured, not adopted (06:15).** Hypothesis: the mean of the two ankle keypoints is
pulled up the image by a lifted foot (a runner, a thrower stepping into the throw), placing the body deeper
for a frame -- 79's 1.5 m depth excursion after the release (526-547) looked like that. play_timeline
ANKLE_PICK "lower" (the ankle lowest in the image = the planted foot): steps > 0.25 m/frame on 393-639
23 -> 15, hops 2 -> 2, but census 1.40 -> 1.53 (KC 11.39 -> 11.49, BAL 11.12 -> 11.30) and root jitter p90
0.030 -> 0.034 (the pick hops between feet). Opt-in constant, default "mean".

**v66 delivered (06:30) = v65 + the quarterback alone on his spot.** The waiter launched it before the catch
code landed, so the catch's first visual check is v67 (queued: + pre-snap hole fill + catch). Strips: the
ball leaves the turf at the snap into 80's hands; 620-638 the carrier holds it at the chest; at 639 it drops
to the turf where the chain lost him (the "ground" segment) and lies there to 647. Footage check of the
surplus KC ids in the pocket after the throw (diag/surplus/): 211 and 170 are both real red-shirted linemen
blocking Baltimore's 99 and 98 -- the play-window KC 11.4 is crowding and near-doubles in the pocket (12/76
0.3 m apart, 79/170 0.7 m, 205/211 0.8 m), the closed "no removal route" thread, not wrong-team labels.

**The in-play fast steps were the depth snap onto the wrong man (06:40 machine clock).** Tracing id 28's
fast steps (584-587, 0.3 m/frame across the field): no ankle keypoints there, the box point moves 1.1 m
over ten frames, the timeline 2.5 m -- depth_snap.snap_ground moved him +2.0 m along his ray at 588 (and
+1.8, +1.7, +1.2 after) onto a teammate's endzone row (28 has none of his own; the footage shows him
engaged with a red blocker beside 75/48), and id 157 -2.0 m at 548. The outlier veto compares a snap with
the body's OTHER snaps, and a run onto the wrong man agrees with itself. New veto_jumps (JUMP_M 1.0,
default on): a snap whose result lies more than 1 m from the body's point on the previous drawn frame,
while the raw point lies within 1 m of it, is undone, frames walked in order. Play window 393-639: steps
23 -> 11, hops 2 -> 0, root jitter p90 0.0301 -> 0.0284 / p99 0.0908 -> 0.0721, census 1.397 -> 1.409;
0.6 m: steps 10 but census 1.47 (right snaps refused). v68 = v67 + this.

**v67 delivered (07:15 machine clock) = v66 + pre-snap hole fill + the catch + the quarterback stance.**
Strips (scratchpad/review_v67/strips): the receiver's arms rise to the ball at 580-582 and close on it at
584 (v66: arms at his sides, the ball on his chest); guard 38 stands on every pre-snap frame (v65: absent
at 240/280/340); the pre-snap sheet shows a full red line. v68 = v67 + the depth snap's jump veto + the
throw's lift waypoint, rendering.
