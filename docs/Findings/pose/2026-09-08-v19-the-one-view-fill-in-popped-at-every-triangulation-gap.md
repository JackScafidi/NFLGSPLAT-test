---
type: findings
date: 2026-09-08
subject: pose
play: play 1 unless it says otherwise
---

# V19: the one-view fill-in popped at every triangulation gap

Moved word for word. [Pose](../pose.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

## v19: the one-view fill-in popped at every triangulation gap (2026-09-08)

Ruler: consecutive records (within 3 frames) of one player where the kind
changes between fused and one-view. Play 1 v18's cache: 22 players carry
both kinds, 577 one-view records sit inside a fused span (frames the
triangulation dropped), 187 boundaries, and at a boundary the pelvis jumps
0.43 m (p90 1.27), the orientation 35 deg (p90 122), body_pose 3.0 rad --
a two-view avatar pops half a metre and spins whenever the triangulation
blinks. The one-view fit placed the pelvis on the box-bottom point and
started from the regressor's pose, agreeing with neither fused block. Now
(05p, fit_mono2d.prev_seq): inside the span the ground point is the fused
pelvis interpolated, the start pose the nearest fused record's, the warm
start at a block boundary the fused params; beyond the span the box point
carries the end's offset, decayed. Measured: 0.43 -> 0.37 m (p90 1.27 ->
0.78), 35 -> 18 deg; with strong inside-span weights (place 10, init 1.0)
0.36 m (p90 0.43), 18 deg -- the pelvis holds, the pose does not. The
decisive ruler: second differences at triples mixing fused and one-view
records against fused-only triples of the same players: 227 mm vs 18
(hands/feet p90 778 vs 140), whatever the weights. One view's keypoints
disagree with the two-view pose along the camera's depth and no weight
settles it; for a gap of a few frames the interpolated two-view pose is
the answer. The gaps: 132 inside spans, p50 3 frames, 77 % under 12. Now
05p leaves one-view frames inside a fused gap of <= max_gap (12) frames to
the timeline's interpolation and fills only the long gaps, and
`place_from_refit` interpolates the refit translation across such gaps.
Play 1 re-run: 105 one-view frames left to the interpolation, boundaries
187 -> 71 (long-gap edges and span ends), the merged cache's jitter p99
763 -> 412 mm and hands/feet p90 144 -> 110 (the fused-only cache: 102).
At the remaining edges the pelvis still jumps 0.36 m: the placement pull
beyond the span was the default 1.0; it now follows the decayed offset
(10 at the edge, 1 five max-gaps out).
