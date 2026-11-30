---
type: findings
date: 2026-09-18
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# The dead ball (v63), hands on the ball, and the throw

> **Corrected later:** the receiver is not 77, and the play is not a touchdown. See [The ball went to the wrong man: receiver 77 and the touchdown retracted](2026-09-18-the-ball-went-to-the-wrong-man-receiver-77-and-the-touchdown.md).

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 3 of 8 of one long entry · [before](../cameras-and-sync/2026-09-18-the-end-of-play-slides-are-the-sideline-camera-tail-cameras.md) · [after](../placement/2026-09-18-the-hidden-linemen-before-the-snap-and-the-pre-snap-hole-fill.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**Id 75 is a real man (03:35).** diag/twin75/: the footage shows a white BAL rusher engaged with the red KC
lineman 48 from 528 to 592, 75's skeleton on the white jersey, 48's on the red one; their boxes overlap (IoU
p50 0.52, box bottoms 0 px apart) because they are locked together, not because they are one man. "75 = a
wrong-team fragment" is withdrawn; a cross-team box-twin rule would have deleted a real player. The census
already counted him right (BAL 10.97).

**v63 (03:30): the clip ends at the dead ball.** 08x has a third end rule between the carrier and the crowd:
the ball on the ground (08y's ball.json, its first ``down``/``ground`` frame after the release: play 1 = 639,
the receiver tackled) is the dead ball, and the clip runs DEAD_AFTER_BALL = 8 more frames for the tackle to
finish (play_end.json: end 639, tail 8, "ball down (08y)"). The crowd rule could not fire on play 1: the clip
ends 21 frames after the tackle and the rule needs 30. The user's standing instruction: "we can end the clip
when the play is dead". Effect: the camera-drift window 647-660 (grid 44-77 px) is no longer drawn at all,
632-647 (12-40 px) still is. 07l on the play (393-639): steps 23 (53 on 393-660), hops 2, census 1.40
(KC 11.39, BAL 11.12), planted 17 %, joints jitter p99 0.36. diag/play_001_v63_hifi_720.mp4 = v62's frames
to 647 (the frames are unchanged; no re-render). Next inside the play: the 632-639 camera drift (78's slide),
the carrier's hands on the ball, 37/166 depth.

**Hands on the ball (04:00, v64 rendering).** render/carry.py: 08y now names the ball's holder per frame in
ball.json (the passer chain 80 then 79, the carrier chain 77 then 71; nobody in flight, on the ground, or
BEFORE THE SNAP -- the centre's hand rests on a ball that stays on the turf, and the first cut marked him a
holder, which would have stood him up with the ball at his chest for 180 frames: caught on the launch
log's "5 holders" and fixed before the render). 05k turns the holder's shoulder and elbow rows toward a
carry pose solved on the real SMPL-X model (both hands in front of the chest a ball's width apart; the
conventions -- +x left, +y up, +z forward, a shoulder about -y swings the arm forward, about -z drops it --
are recorded in carry.py), ramping over 4 frames at each edge of a holding stretch, and draws the ball at the
posed wrists' midpoint + 6 cm along the facing. Smoke render 594-606: the ball sits in both hands at the
chest (scratchpad/review_smoke/render_ball_f594.png); v62 had it floating a hand's width ahead. Known seam:
the last two windup frames before the release use the path's rising z (a chest-to-shoulder pop at 525-527);
the throwing arm is the next ball thread. Also seen: the receiver's id changes 77 -> 71 at 624-628 (the same
man, 0.2 m apart, both drawn for 5 frames -- under the twins rule's 8), so the carrier chain's "hand-off" at
629 is an id change, not a fumble.

**The throw (04:25).** carry.py's second half: two key arm poses solved on the model (COCKED: the ball beside
the ear, the elbow out, the left arm pointing at the target; RELEASE: the throwing arm extended up and forward,
the left arm dropping across), a schedule around ball.json's release (the arms cock over 6 frames, swing over
8 with the release pose on the release frame, fade back to the fit over 8), the ball in the throwing hand
(the wrist + 8 cm along the forearm) until it flies; 05k --throw-hand R|L (default R; play 1's passer is
right-handed). Smoke render 512-532 (scratchpad/review_smoke/render_ball_f512.png): windup 514-518, the arm
up 520-524, release 526, flight after. The slerp from the carry to the cocked pose passes through a
straight-arm-out frame or two (the elbow's flexion axis turns from y to z) -- brief, left as is. The first
solve of the key poses sat in local minima (the arm never rose); seeds from the verified conventions fixed it.
v64 = v63 + carry + throw, rendering.
