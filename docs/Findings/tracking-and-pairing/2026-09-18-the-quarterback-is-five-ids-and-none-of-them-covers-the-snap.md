---
type: findings
date: 2026-09-18
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The quarterback is five ids, and none of them covers the snap

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 8 of 8 of one long entry · [before](2026-09-18-guessed-teams-on-short-fragments-and-the-men-missing-before.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**The quarterback is five ids and none of them covers the snap (05:45).** Identity's QB role sits on
22 (sideline 14-171 + endzone 125-156: the walk to the line), 93 (endzone 197-237) and 95 (endzone
214-220), 33 (sideline 281-288, five frames behind the line) and 49 (sideline 509-639, after the
throw). Between 238 and 508 -- the set formation, the snap, the dropback and the pocket -- no id with
his role has a box in either camera. At endzone frame 245 (sideline 260) the boxes at his spot are
the centre 17 (bottom 638) and a second endzone track 164 (tid 22, 230-362, bottom 630, cx 922):
the QB under centre shares the centre's box bottom because his feet are hidden, so 164's ground
point IS the centre's spot, 1.2 m short of his own -- the very 1.22 m join jump the span hold
measured on 164 and dropped. The sideline never sees him behind the line (33's five frames are
the exception). This is an identity thread: link 22 -> 93/95 -> 164 -> 33 -> 49 as one man from the
formation (the endzone box above the centre, the role), and place him 1.2 m behind the centre
while he is under centre, then by the sideline once it has him. Not a timeline rule; next session.

**The quarterback before the snap cannot be drawn from data (06:05).** Role-restricted hold tried:
33 (role QB, five sideline frames) held 124 frames, drawn 51 after the span rule, KC pre-snap 9.64
-> 9.94 -- but 33 stands at y -5.3, five metres beside the centre (y 0.0), not behind him: the role
came from the formation rule, not from where he is. Endzone track 164, the only box at the centre's
spot besides the centre's, IS the centre (top 405 vs 397, bottom 628 vs 637, cx 922 vs 927, a second
track of one man), and no id has a keypoint at the quarterback's helmet at endzone 245: the
detector merged him into the centre's box in both cameras. A body there would be invented.
FORMATION_ROLE_STILL_M = None (the code stays, measured). The pre-snap deficit is now understood
and left: KC shows ten men for three seconds because the eleventh is inside another man's box.

**Despike window 3 measured and denied (06:20):** hops 2 -> 4 (new ones on 75, 79, 37), steps 53 -> 51,
hip reprojection unchanged. DESPIKE_HALF stays 2 (knob added).

**Next threads (06:25), all in identity/pairing, each with its evidence above:** (1) the pile depth
of sideline-only linemen (37/166: the sideline-only man drawn half a metre into his neighbour; the
endzone sees them a metre apart) -- a cross-view depth ruler for one-view body-frames first, then
whether a bias is correctable; (2) the end-of-play slides (53 steps > 0.25 m/frame on real men
while the sideline camera pans; the depth axis again); (3) 75, a 49-frame wrong-team fragment on a
Kansas City lineman (kit -0.30); (4) the quarterback before the snap is inside the centre's box in
both cameras and stays undrawn. The user's video verdict on v60 decides what matters first.

**One endzone body, one sideline body (06:45).** The depth snap slides every sideline body along its
ray to the nearest same-team endzone body; on the live window 116 of 4337 snaps had two claimants
(205/211 x10, 72/81 x10, 49/76 x13, 40/194/198 x9, 79/211 x8 ...) -- two sideline ids pulled onto one
man. depth_snap.EXCLUSIVE: the nearer ray keeps the body, the other stays at the sideline's own
point. A/B: hops 2 -> 0, steps > 0.25 m/frame 53 -> 45, but BAL 10.98 -> 11.10, exactly 11/11 49 ->
47, pile pairs 15 -> 17 (the unsnapped duplicate no longer lands on its man, so the twin rule's 0.2 m
misses it and it stands 0.3-0.6 m off). Motion better, count worse: not shipped, EXCLUSIVE = False
(knob exclusive on snap_ground; test added). 37/166 is not among the double claims -- that double
is 166's own foot point, not a snap.
