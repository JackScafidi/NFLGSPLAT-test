---
type: findings
date: 2026-09-08
subject: pose
play: play 1 unless it says otherwise
---

# V15: the one-view bodies refit to the keypoints

Moved word for word. [Pose](../pose.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

## v15: the one-view bodies refit to the keypoints (2026-09-08)

Half of the rendered bodies are one-view (the sideline alone) and took the
monocular regressor's pose, which sits near the mean pose: measured on v14,
their joints move 0.21 m/s in the body frame (pose only, orient and transl
zeroed, `fit_mono2d.body_frame_speeds`) against 1.0 m/s for the
triangulated bodies -- mannequins gliding across the turf. The 2-D
keypoints (05m) exist for every tracked person and carry the articulation.
`pose.fit_mono2d` + `scripts/05p_refit_mono.py` (stage `refit_mono`, after
`refit`): per frame, least squares over SMPL-X (body_pose, orient, transl)
to the sideline keypoints through that frame's camera, the lower ankle on
the turf (the depth one view cannot see), the pelvis over the box-bottom
ground point, an L2 prior, a pull to the regressor's pose, a temporal
term; started from the regressor's pose and HEADING (a 12-heading search
picked the mirrored heading on a symmetric body and the fit then extended
the arm toward the camera instead of raising it: 0.31 px vs the truth's
1.09, wrong by 0.5 m -- the synthetic test in `tests/test_fit_mono2d.py`).
Records merge into 05f's cache; the fused record wins; the 05f cache is
kept as `poses_refit_fused.json` and a re-run starts from it. A frame
whose fit reprojects over 20 px keeps the regressor's pose.

Probe (ids 0 and 8, 343 frames): reprojection of the regressor's placed
pose 34 px -> 2.5 px; body-frame joint speed p50 0.21 -> 0.55 m/s (p90 1.3
-> 2.3). Cost 0.6 s a frame (least_squares max_nfev had been max_iter x 10
and a noisy frame ran 400 iterations); stride 2 (the timeline interpolates
axis-angles between records, 05k renders at stride 2), 6 workers.
Full run on v14's caches (04:32-04:43): 42 players with sideline keypoints
outside the fused refit, 3718 of 3721 frames fit (stride 2; 3 over the 20 px
gate); reprojection median 35.6 -> 3.3 px; body-frame joint speed p50 0.17
-> 0.56 m/s (p90 1.34 -> 2.98). The one-view bodies now move about half as
much as the triangulated ones instead of a sixth. The unobserved joints
(spine, collars, feet: 8 of 22) sit on the prior and pull the median down;
the reprojection is the keypoints' own noise at 130 px bodies.
`diag/play_001_v15_hifi_720.mp4` = v14 + this stage (nothing else changed).
Jitter (body-frame joint series, median second difference over median
first difference between records): fused refit 2.16 at step 1 and 2.16 at
step 2, one-view refit 1.70 at step 2 -- the one-view fits are no rougher
than the triangulated ones (both are noise-dominated at 8-15 mm a record),
so no extra smoothing on the mono records.
Validated against the fused refit (`05p --validate`: the mono fit run on
the frames the triangulation covers, scored against it; 365 frames at
stride 8): pelvis-aligned joint error p50 0.18 m for the regressor's pose
AND 0.19 m for the mono fit -- the reference's own noise floor (the fused
refit's rms to the triangulated joints is 0.087 m and those joints carry
~0.1-0.2 m at 8 px from 100 m), so the 3-D ruler cannot rank the two; the
mono fit's measured gains are 2-D (43 -> 3 px on those frames) and, with
the tilt prior, the lean. Without the prior the one-view fits leaned 34
deg (p50) against the truth's 16 (one view trades lean against depth);
`tilt_weight` 3 -> 21 deg, 10 -> 20 deg (|diff| 7, none past 60, p90 joint
error 0.31 -> 0.26 m), adopted at 10 past 20 deg. The pelvis of a one-view
body sits 0.46 m (median) from where the two-view fit puts it: the
box-bottom ground point against the triangulated pelvis -- the placement
ambiguity of one view, not the pose. HONEST CORRECTION to the motivation
above: the fused bodies' 1.0 m/s "body-frame motion" is mostly per-frame
jitter (8 mm a frame, second differences twice the first), so the
regressor's 0.17 m/s was not a sixth of real articulation; what the
keypoint fit adds is what the stills show -- strides, bent arms -- and the
2-D agreement, not a 3-D number.
On the real one-view set the prior is a wall: 3718 records lean p50 20,
p90 21, p99 21 deg (the fit wants more lean everywhere and stops at the
free angle), where the fused bodies spread 16 / 39. The lean points toward
the sideline camera 40 % of the time (cos > 0.5; fused 23 %) and away 21 %
(fused 12 %): a camera-ward bias, the depth ambiguity, not a travel lean
(cos with the travel > 0.5: 40 % vs 29 %). Untried: a quadratic prior from
zero tuned to the fused spread instead of a free angle and a wall.
Heading (`--validate`, 365 two-view frames, the fit's facing against the
fused fit's on the ground plane): |diff| p50 21 deg, p90 51, facing the
wrong way (over 90 deg) 3 % -- the regressor's heading prior plus the fit
gets the facing right on 97 % of frames; with the tilt prior the
pelvis-aligned joint error is 0.16 m against the regressor's 0.17.
Render (05:21): 69 posed players (v14 55), 3 default-posed, 16 bodies a
frame as before. Stills against v14 (`diag/p1_v14_v15_strip.jpg`, temporal
crops `diag/p1_v14_v15_motion.jpg`): the one-view bodies articulate --
running strides, bent arms -- where v14's walked upright; no flailing, no
broken bodies. v15 is the deliverable.
