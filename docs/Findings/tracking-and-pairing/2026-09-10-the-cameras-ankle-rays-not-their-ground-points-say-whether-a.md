---
type: findings
date: 2026-09-10
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The cameras' ankle RAYS, not their ground points, say whether a pair is right

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## The cameras' ankle RAYS, not their ground points, say whether a pair is right (2026-09-10)

Chasing the motion man's arms at 262-270 produced a false lead worth keeping.
The two cameras' ankle ground points (each camera's ankle ray taken to z = 0.08)
disagree by 1.11 m in x for him where every other player's agree to 0.20 m, which
looks like a mis-pair. They are not: the two rays miss each other by 0.15 m. The
sideline camera is nearly horizontal, so a ray that passes within a hand's width
of the truth lands a metre away on the turf, and the ground-point difference is
mostly the z assumption. The ray miss is the honest test: 3189 of play 1's frames
have confident ankles in both cameras, they miss by 0.15 m at the median, and 1 %
by more than 0.6 m. `05p --two-view-max-miss` (default 0.6 m) leaves those frames
to the one-view pass.

What the arms actually are: at 262-272 the temporal keypoint filter throws out
his left elbow and wrist (the crowd), so no camera constrains that limb and only
the L2 pose prior holds it. `Mono2DConfig.unseen_temporal_mult` holds an unseen
limb at the pose it had instead. MEASURED at 6 (ids 9 and 12): the runner's arm
speed p90 in his own frame went 10.8 -> 11.7 m/s and the footage strip is
unchanged. It does not help: the limb is unseen for two or three frames at a
time, so holding it only delays the snap back, and the pose it is held at came
from the frame the detector had already lost. OFF by default. If this is picked
up again, the thing to hold an occluded limb with is a real pose prior (a
learned one, or the player's own pose distribution over the play), not the
previous frame.
