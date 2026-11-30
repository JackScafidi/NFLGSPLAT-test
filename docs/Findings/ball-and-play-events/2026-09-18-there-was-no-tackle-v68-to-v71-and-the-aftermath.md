---
type: findings
date: 2026-09-18
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# There was no tackle: v68 to v71 and the aftermath

> **Corrected later:** the receiver is not 77, he does not step out, and the play is not a touchdown. See [The ball went to the wrong man: receiver 77 and the touchdown retracted](2026-09-18-the-ball-went-to-the-wrong-man-receiver-77-and-the-touchdown.md).

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 6 of 8 of one long entry · [before](../placement/2026-09-18-lower-ankle-placement-not-adopted-the-depth-snap-onto-the.md) · [after](../rulers/2026-09-18-the-left-guards-endzone-body-a-side-by-side-and-the-blend.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**There was no tackle (07:00 machine clock).** The footage (diag/tackle/): the receiver runs alone along the
far sideline and steps out of bounds at ~639; no Baltimore body is within 7 m of him on the timeline from 612
on. His track ends at 638, the carrier chain lost him, 08y wrote the ball to the "ground" there and the
render dropped both man and ball on the frame the play ended. Two changes: (a) 08y keeps the ball in the
lost carrier's hands ("held", the holder stays him) unless he was seen on the ground; 08x's dead-ball rule
counts "held" (a carrier the tracker loses is a dead ball: out of bounds or under a pile) -- play 1 still
ends at 639, clip to 647; (b) timeline.hold_to_end, applied by 05k after loading (NOT in the loader: a first
cut there fed the held body back into the ball chain, the ball was "carried" to 647, no dead ball was found
and the clip ran to 660 again): a body drawn within 3 frames of the dead ball keeps its last state through
the tail, so the receiver stands at the sideline with the ball while the clip ends. The lying body drawn at
640-647 (184) is a fallen man near the pocket, 12 m away, not a tackler. v69 = v68 + this.

**v68 delivered (07:35 machine clock) = v67 + the depth snap's jump veto + the throw's lift waypoint.** Strips
(scratchpad/review_v68/strips): the throw's windup keeps the arm in front (516: the ball at the shoulder, elbow
bent; v66 had it out at arm's length to the side); id 28 moves smoothly with his blocker through 578-592 where
he used to jump 2 m deeper at 588; 157 likewise at 546-556. v69 = v68 + the aftermath (the receiver keeps the
ball and stands through the tail), queued.

**v69 delivered (08:20 machine clock) = v68 + the aftermath.** Strip render_ball_f632 (scratchpad/review_v69):
the receiver keeps the ball at his chest and stands at the sideline through 646 where v68 dropped him and the
ball at 639; the late fragment 185 (a red body, 639-660) walks in beside him from 640 -- check whether he is a
teammate arriving or a ghost before touching him. diag/play_001_v69_hifi_720.mp4 is the current best.
Rulers on the play window 393-639 (v68's timeline; the aftermath acts after it): steps 11, hops 0, census 1.41,
root jitter p99 0.072, joints jitter p99 0.36; pre-snap |KC-11| 0.43. Threads left open: the far-field camera
drift 632-647 (78 slides), pocket near-doubles after the throw, 212's alternating box (a pair under one id),
the gait's arm swing (opt-in, strip pending).

**Runners' arm swing: measured, left opt-in (08:40).** gait.arm_rotvecs pumps the arms opposite the legs where
the gait is on (ARMS / 05k --gait-arms). 07l's joint jitter does not move (p90 0.122, p99 0.356 either way: that
ruler is orientation and leg-phase jitter), and the strips of runners 3 and 9 at 440-454 (review_v69 vs
review_smoke_arms) are a wash from the follow camera behind them -- both show arms at the sides, the gait's a
little more regular. Neither ruler moves, so the flag stays off; re-judge on a play with a side-on runner.

**The receiver drawn twice after stepping out (08:50).** v69's tail strip showed a second red body beside
the held receiver from 640: id 185, born at 639 two to three metres from where his track ended -- the same man
re-identified (footage diag/tackle/player_185_f640.jpg: one red man at the sideline). hold_to_end now takes
the teams and drops a same-team track born at or after the dead ball within 3 m of a held body's spot on the
held frames, so the held body owns the spot and keeps the ball. v70 = v69 + this.

**v71 delivered (10:05 machine clock) = v70 + twins 0.4 + the 4 m re-identification radius. CURRENT BEST:**
diag/play_001_v71_hifi_720.mp4 (218 frames, 213-647). Strips/sheets (scratchpad/review_v71): the receiver
alone with the ball through 646; the pre-snap line full; the play from the snap to the sideline coherent, the
ball visible in flight 537-561. Rulers on this timeline: play window 393-639 steps 11, hops 0, census 1.29
(KC 11.10, BAL 11.06), root jitter p99 0.072, joints jitter p99 0.36 (the gait's own foot strikes; yaw jitter
median p90 0.66 deg/frame^2); pre-snap 213-383 |KC-11| 0.345, exact-eleven frames 112 of 171. Open threads, in
order of what a viewer sees: the far-field slides 632-647 (the sideline camera's drift; two re-solves rejected),
the pocket's near-doubles after the throw (real men crowding, no removal route), the left guard's pre-snap holes
234-263 (his sideline id 82 is a partial box that may be the quarterback's upper body early on; no endzone id
of his own), the runners' arm swing (opt-in, a wash on strips).
