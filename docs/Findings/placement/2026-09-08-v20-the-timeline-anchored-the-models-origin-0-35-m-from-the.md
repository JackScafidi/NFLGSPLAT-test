---
type: findings
date: 2026-09-08
subject: placement
play: play 1 unless it says otherwise
---

# V20: the timeline anchored the model's origin, 0.35 m from the pelvis

Moved word for word. [Placement on the field](../placement.md) · [untouched original](../../Archive/findings-2026-09/placement.md)

## v20: the timeline anchored the model's origin, 0.35 m from the pelvis (2026-09-08)

Found while chasing the last 0.35 m of the boundary jump (it survived the
placement weight and the sideline-only ground points): the SMPL-X rest
pelvis sits at (0.003, -0.351, 0.012) in model axes, and neither
pose.forward_kinematics nor the smplx model rotates that root offset --
the pelvis is always rest pelvis + transl, in WORLD axes. `placed_vertices`
put the model's origin at a state's xy, so a body with no refit record
(one-view sideline records, default poses) stood 0.35 m from its box
point along -y, toward the sideline camera; a record-placed body (xy =
transl) stood at its fitted pelvis. The two disagreed by 0.35 m, so a body
popped by that at every record boundary, and every earlier comparison of
"transl" against a ground point carried the constant: the "pelvis 0.46 m
off" in the 05p validation, the box point's "-0.32 m y bias" in the
ankle measurement (against the true pelvis: bias x -0.01, y +0.04, p50
0.52 m). Now `placed_vertices` anchors the pelvis joint at xy,
`place_from_refit` places records at transl + rest pelvis (per betas,
`rest_pelvis_xy`), and 05p interpolates the fused PELVIS across and beyond
a span. Play 1 re-run: the pelvis jump at the 71 boundaries 0.35 -> 0.05 m
(p90 0.14), the merged cache's jitter p99 408 -> 311 mm; the orientation
still turned 17 deg (p90 32) and body_pose 0.9 rad at a long-gap edge --
one view's keypoints against the two-view pose along the depth -- so a
one-view block now cross-fades into the fused block it borders
(`fit_mono2d.blend_params`, per-joint slerp, w = 1 at the edge to 0 a
max-gap away): boundaries pelvis 0.01 m, orientation 2 deg (p90 4),
body_pose 0.10 rad; the merged cache's jitter p99 260 mm and hands/feet
p90 103 against the fused-only cache's 255 / 102 -- the one-view records
no longer add roughness. v20 = v19 + pelvis anchoring + cross-fade (10:13,
`diag/play_001_v20_hifi_720.mp4`; stills against v19 in
`diag/p1_v19_v20_strip.jpg`: the same 22 bodies, the recordless ones
shifted onto their feet points; no regression). v19 (09:28) = v18 + the
short-gap rule, stills identical to v18.
