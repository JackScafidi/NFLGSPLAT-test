---
type: findings
date: 2026-09-16
subject: motion
play: play 1 unless it says otherwise
---

# The smoothers break at a half turn: the unwrap, adopted

> **Corrected later:** the endzone columns of the unwrap A/B are invalid; its other columns stand. See [Hip triangulation, retracted: the endzone side was half a second off](../rulers/2026-09-16-hip-triangulation-retracted-the-endzone-side-was-half-a-second.md).

Moved word for word. [Motion and smoothness](../motion.md) · part 21 of 32 of one long entry · [before](../pose/2026-09-16-torso-bounds-keyframe-turns-and-the-v49-recipe-spine-box-20.md) · [after](2026-09-16-geodesic-residual-no-effect-v47-affirmed-live-hops-on-the.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**FOUND ON THE FOOTAGE: the smoothers break at a half turn (2026-09-16 17:50).** The loop's first
footage-first pass on the two flailers the ruler still names (ids 0 and 38, 18-19 % of their standing
frames with a hand or foot past 0.10 m/frame) went: flail frames listed per id (scratch
probe_flail_frames) -> 05q strips at those frames -> the drawn legs leave confident keypoints. Id 0
(BAL 21, standing still at the snap, sideline keypoints at confidence 1.0 on every leg joint, no endzone
view): drawn legs splayed 45 deg on frames 302-312 and again 366-374 while the CACHE's own legs
reproject 3-5 px onto the same keypoints (scratch probe_id_legs: lower joints p50/p90/max 3.8/4.5/4.7
px over 280-340; 3.1/6.4/8.2 over 356-390). Id 38 (KC 55, a lineman): drawn legs collapse on 446-458,
cache 4.4-6.5 px. So the damage is made AFTER the fit, in the timeline, and it is smooth.

Mechanism: a body with its back to the sideline camera has |global_orient| near pi (id 0: 2.99 ->
3.19 rad over 286-322, crossing pi at 302-308). The keyframe SLERP (interp_axis_angle) returns
scipy's canonical vectors (|v| <= pi), so the vector FLIPS SIGN at the crossing, and the component-wise
orientation Gaussian (sigma 4, shipped v48) averages antipodal vectors: the timeline's |go| collapses
3.1 -> 0.64 and the yaw swings 87 -> -53 -> 178 -> 125 -> 90 deg over 300-314 (scratch
probe_orient_flip), sideline lower joints 30 px / upper 45 px against 3-5 px either side. The
body_pose Gaussian is exposed the same way in principle (joints never near pi in practice). The jitter
ruler cannot see it (a smooth 14-frame sweep), the hinge ruler cannot (the pose is fine, the frame is
wrong), the census cannot; only the footage and the sideline reprojection at the timeline's placement
did. Exposure on the whole clip (scratch count on the cache, keyframes canonicalised as the SLERP
does): 12.4 % of keyframes within 0.3 rad of pi, 46 sign flips; the three ids with the most flips are
9 (the runner, 11), 0 (10) and 38 (7) -- exactly the runner's flailing arms of v44 and the two flailers
left in v49. Each flip corrupts ~2 sigma frames either side.

Fix (commit 6d4c898): timeline.unwrap_axis_angles re-expresses each row as the representation
nearer the previous row (a rotation by a about u is a rotation by 2 pi - a about -u; the rotations are
unchanged) and build_timeline applies it to global_orient AND body_pose before the smoothers
(unwrap=True; False = v49). Tests: a sweep through a half turn is continuous after unwrapping; the
plain Gaussian on it is off by > 30 deg (negative control), the unwrapped one < 2 deg. A/B at the
timeline's placement on ids 0 / 38 and the play-wide rulers: below. Also seen in the cache: the fit's
own free vectors reach |go| = 1289 rad (205 turns, harmless to the rotation) and 14 keyframe pairs jump
> 3 rad in the raw vector (the two-view seed's representation vs the chain's; the temporal term at 3.0
fights those) -- a fit-side hypothesis for later, small population.

**Unwrap A/B at the timeline's placement (2026-09-16 18:05; scratch probe_orient_flip2) -- ADOPTED.**
Sideline reprojection of the drawn body (lower joints / upper limbs, px) and its yaw, v49 timeline
(no_unwrap) vs the fix (unwrap), on the frames the strips showed:

    id 0, 300-314   no_unwrap lower 5 -> 31 -> 6, upper 6 -> 45 -> 4, yaw 76 -> -53 -> 178 -> 90
                    unwrap    lower 3.0-4.8, upper 1.7-2.8, yaw 83-88 throughout
    id 0, 364-380   no_unwrap lower 8 -> 37 -> 8, yaw 89 -> -180 -> -53 -> 67
                    unwrap    lower 4.6-9.8, yaw 82 -> 71 (a real slow turn)
    id 38, 446-460  no_unwrap lower 12 -> 44 -> 36, upper 6 -> 48 -> 20, yaw 131 -> 171 -> -118 -> 44
                    unwrap    lower 4.9-9.6, upper 2.8-8.7, yaw 117 -> 96

Play-wide, every drawn body on 300-460 (n 3176): joint jitter p90 0.0352 -> 0.0326, sideline limbs
p50/p90 7.3/16.3 -> 7.1/15.0, endzone lower joints p50/p90 51.8/128.7 -> 51.8/129.5 (unchanged; that
ruler counts every body against whatever the endzone has under its id, so its level is not the six-id
scorer's). Better on every ruler the change can reach, neutral on the other camera: shipped as the
default (commit 6d4c898). 07l v50 and render v47 (chained behind v46; v46 is the v49 timeline and is
the before-footage) follow; the strips of ids 0, 38 and 9 from v47 are the affirm/deny.

Retracted (18:00, twenty minutes after writing it): I wrote here that the keyframe-turn ruler
(scratch probe_keyframe_swings, "turns > 45 deg 0.25 -> 0.03 %") differenced raw vectors and so
counted representation flips as 360 deg turns. Reading the probe: it measures body_pose joints as the
RELATIVE rotation's magnitude (ra.inv() * rb), representation-free, and never touches global_orient.
The temporal-weight number stands as measured. The lesson stays for any ruler that does difference
raw vectors; none of the shipped ones do.

Spine past 90 deg -- who and where (cache, live play, 18:20): every id with more than 11 such
keyframes stands within 2.3 m of the line of scrimmage (11, 12, 3, 17, 19, 166 on the Kansas City
side at 1.1-2.3 m; 13, 4, 1 on the Baltimore side at 0.6-1.0 m; 84) -- the two lines, crouching for
real, as the 13 / 4 strips showed. Off the line: the runner 9 (11 keyframes at 100-114 deg around the
handoff and the tackle) and 5 (two frames). The "29 % of frames past 90 deg" is the linemen; the
non-lineman spine hypothesis is DENIED by the population and closed.

Fit-side exposure (scratch probe_raw_jumps): 14 keyframe pairs on the clip jump > 3 rad in the raw
global_orient vector; 11 of them are pure representation jumps (|dv| ~ 6.28 = 2 pi, relative rotation
0-4 deg, the fit's own sideline error 3-8 px either side: the data term won and the temporal term's
2 pi residual cost nothing visible). The exceptions: the runner 9 at 326-338 (three jumps, sideline
13-18 px around them against 3 px outside), 28 at 472-474 (9 -> 27 px, post-whistle), 78 at 642-660
(a broken post-whistle track, hundreds of px, |go| 14 rad). A geodesic temporal residual (the relative
rotation's angle instead of p - prev) would remove the artefact; small population, needs a whole-play
refit and the cross-view scorer -- queued behind the v47 review.

**07l v50 = v49 + the unwrap (2026-09-16 18:15).** Only the joint rulers can move (the unwrap touches
rotations, not placement): jitter p50/p90/p99 0.0106/0.0354/0.112 -> 0.0104/0.0326/0.069, speed p90/p99
0.091/0.218 -> 0.085/0.141; steps (live 7, none over 0.6), root jitter, census 1.50 / 2.51, hinges 0/0
all unchanged. The p99s are the number to watch: a third of the worst joint motion on the live play
was the half-turn artefact.

Flail ruler under the unwrap (scratch probe_flail, v49 -> v50): standing body-frames with a hand or
foot past 0.10 m/frame 80 -> 48 of 2680 (3.0 -> 1.8 %); id 38 19 -> 7, id 0 28 -> 10, the runner's 2
gone; spine > 90 deg 1062 unchanged (the linemen), collars 0. What is left: 0 (10), 13 (8), 38 (7),
166 / 3 / 204 (4 each) -- next strips.

Strips under the unwrap (05q, sideline, scratch review_v50; the same frames as the v49 strips): id 0
at 300-314 -- the drawn skeleton sits on the keypoints in all eight frames, legs straight, the splay
gone; id 0 at 370-377 (frame by frame) -- the skeleton follows a real quick step with a teammate
crossing behind him, the drawn left leg a few px off the green at 372-376 and nothing like the
45 deg kick of v49. The two v49 flail windows of id 0 are AFFIRMED fixed on the footage. What the
flail ruler still counts on him (373-378 ankle 0.11-0.24 m/frame; 388-391 wrist 0.10-0.13) is that
step and a hand; on 38 and 13 the remaining wrist flags are 0.10-0.14 m/frame (3-4 m/s) hand-fighting
at the line, which the 410-424 strip of 38 already showed following the keypoints. The 0.10 m/frame
threshold now sits at the level of real hands; the flail ruler has done its job on this play.

Review tools promoted from the scratchpad (2026-09-16 18:15): `scripts/05v_render_strips.py` cuts
per-id strips from the RENDERED frames through the render's own follow camera (`--spec PID:START:COUNT:STEP`,
pass the 05k eye offset / fov) and contact sheets (`--sheet FRAMES`); `scripts/07m_measure_fit_reprojection.py`
prints a pose cache's own per-frame reprojection of one id (lower joints / upper limbs px, knee angles) --
read it beside the 05q strip of the same frames: if the cache is on the keypoints and the drawing is not,
the timeline made the damage. Tests in tests/test_review_tools.py. The loop per flagged id is now: flail /
07l names the id and frames -> 07m (is the fit right?) -> 05q strip (footage) -> 05v strip (render) ->
affirm/deny.
