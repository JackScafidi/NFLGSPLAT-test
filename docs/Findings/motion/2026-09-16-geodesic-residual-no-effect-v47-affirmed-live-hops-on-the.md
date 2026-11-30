---
type: findings
date: 2026-09-16
subject: motion
play: play 1 unless it says otherwise
---

# Geodesic residual no effect; v47 affirmed; live hops on the footage

Moved word for word. [Motion and smoothness](../motion.md) · part 22 of 32 of one long entry · [before](2026-09-16-the-smoothers-break-at-a-half-turn-the-unwrap-adopted.md) · [after](2026-09-16-v51-the-orphan-rule-id-40-and-the-four-live-hops.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**Geodesic temporal residual: measured, NO EFFECT, closed (18:20).** Ids 9 / 0 / 38 / 28 refitted with
`--temporal-geodesic` (505 records) against the shipped cache, cross-view scorer at the timeline's
placement: joint jitter p90 0.0448 vs 0.0449, endzone lower p50/p90 13.8/20.4 vs 13.7/20.3, sideline
limbs 7.6/15.2 vs 7.7/15.4; the runner's own sideline error on 316-344 identical frame by frame (07m).
The 2 pi residual was harmless because the data term wins it every time. `Mono2DConfig.temporal_geodesic`
stays False; the raw jumps stay in the cache as a curiosity.

**v47 delivered and AFFIRMED on the render (19:15).** v46 = the v49 recipe (07l v50's cache, the
v49 timeline), v47 = the same cache with the half-turn unwrap; 720p clips in diag. Per-id strips cut
from both renders through the follow camera (scripts/05v, scratch review_v46 / review_v47/strips):
id 0 (Baltimore 21) at 300-314 -- v46 spins him through a full garbage turn over twelve frames
(side-on, bent double, crouched, back again), v47 shows a man standing with his back to the camera
in all eight frames. Id 38 (Kansas City 55) at 444-458 -- v46 has him collapse to the turf and lie
with his legs up, v47 has him upright in a blocking stance stepping sideways. These are the two
bodies the user's "funky angles, flailing" would have named on this stretch, and the fix is on the
footage, not only on the rulers.

The runner at the handoff (05q strips 322-336, both cameras): sideline -- the drawn body follows the
keypoints with a whole-body offset of ~15 px on 324-334 (a motion-blurred 100-px body between the
linemen); endzone -- id 9 has endzone rows on 322-324 only, and there the green keypoints sit on a
BLURRED figure passing between two linemen (the runner at speed, half-hidden), then nothing until 336
where his placement projects behind the quarterback. Hypothesis: the endzone term (weight 0.3) on those
two blurred endzone frames, carried by the temporal chain, is the 13-19 px; test = refit id 9 one-view
only and read 07m on 316-344 (running).

Result (18:30): one-view only, the runner's own sideline error on 324-336 drops 13-19 -> 3.5-9 px (lower)
and 4-17 -> 1.5-4.5 (upper) -- but his knees go 62-115 deg -> 3-27 deg: a sprinter drawn with straight
legs laid along the sideline ray, the one-view failure the cross-view scorer closed on 09-15. The endzone
has two blurred frames here and nothing to score the legs against. Neither cache oscillates the knees
stride by stride, so both are the 2D ambiguity; the two-view stays (its legs bend, its 15 px is the
price). NOT adopted; the runner at the handoff is left as it is.

**Live hops on the footage (05q strips at 07l v50's two worst live steps, 18:25).** Id 40 (BAL) at
387-394: the drawn body stands on EMPTY TURF between two Baltimore men with no green keypoints -- the
sideline has no detection of him on those frames (scratch probe_unseen_frames: seen by the endzone
only), so his ground point is the endzone's own foot point, which is blind along the field's long
axis (x) at 88 m; the hop (0.30 m/frame at 390-394) is that point wandering. Id 203 at 366-373: an
eight-frame fragment on the Kansas City line with NO TEAM (drawn in the default kit -- yellow in 05q),
sideline-only, its skeleton offset from the pile. Population on the live play: 3615 body-frames, 153
endzone-only (ids 40: 33, 37: 36, 38: 30, 17: 18, 74: 16, 198: 8, 15: 5), 8 teamless (203 only), 93
drawn with no detection in either camera (gap fill; the long ones are 153 gliding 3.15 m over 435-454
and 4 gliding 2.13 m over 444-457 in the pile, both under the 30-frame bridge). None of the six worst
live steps is on an unseen frame: they are endzone-only (40) and sideline-only fragment (203) frames.
Hypotheses: (a) on endzone-only frames slide the endzone point along the ENDZONE's own ray to the x
interpolated from the id's sideline-seen frames (its projection into the endzone is unchanged, the
blind axis comes from the camera that sees it) -- rulers: live steps, endzone lower joints (must not
move), census (must not move), metres moved; (b) a teamless fragment shorter than the rider length is
not drawn; (c) the gap bridge 30 -> 10 frames for the two gliders (measure the census cost).

(a) built as `render/blind_axis.hold_blind_axis` (slide along the endzone's own ground ray to the
sideline-interpolated x; the endzone image of the body is unchanged by construction), wired into
load_play_timeline (`blind_axis=`), unit-tested. First A/B (18:35, per-frame cap 4 m, one-sided hold
within the 30-frame window): 635 body-frames slid on the clip (median 0.60 m, max 3.27); live steps
7 -> 9 -- WORSE; census 1.50 -> 1.50 with both teams nearer eleven (KC 10.98 -> 11.08, BAL 11.42 ->
11.32); endzone lower p50 51.8 -> 51.3, sideline and jitter unchanged. What happened: id 40's
387-395 ghost is GONE -- slid onto the man he is, the dedupe box then takes him as the copy he was
(a twelfth Baltimore body), which is the census gain; but a per-frame cap let an eight-frame
endzone-only fragment (198, 453-456) flicker on and off the slide at 0.4 m/frame, and a one-sided
hold pinned it to a sighting a second old. Rebuilt: a run of endzone-only frames slides whole or not
at all (its median slide against the cap) and a one-sided hold reaches 6 frames, not 30; re-measuring.
(b) built as `timeline.orphan_ids` (a teamless id drawn on <= 40 frames is dropped; census unaffected
by construction), unit-tested, wired after the rider rule; measured with (a)'s rerun.

Rerun (18:50): with (b) in both arms, the per-run hold still LOSES -- live steps 5 -> 7, census
1.50 -> 1.60 (KC 10.98 -> 11.09), endzone/sideline/jitter unchanged, 611 body-frames slid -- and id
40's path on 385-395 moves by only 0.1-0.3 m: the endzone's own x drift there (-27.1 -> -25.2 in ten
frames) agrees with the sideline sightings on both sides, so he is RUNNING at 6 m/s and the ghost on
the strip is a lateral offset the hold cannot touch. (a) REJECTED, kept opt-in
(`load_play_timeline(blind_axis=True)`) with its numbers in the module. (b) ADOPTED: live steps
7 -> 5 (203's two gone), census unchanged. Commit 6cb2a1a.

The absolute step ruler counts sprinters: four of the five live steps left are id 40's strides at
0.26-0.33 m/frame (8-10 m/s, a defensive back in coverage) and none of the five is a step that
disagrees with its neighbours. New ruler `motion_rulers.jerk_steps` (commit c299ddb): a contiguous
step more than 0.15 m longer than the median of its neighbouring steps (3 each side) -- a hop, not a
stride; 07l prints it beside the absolute count (which stays for teleports). 07l v51 (orphan rule in)
follows; the hop count on the live play is the number to carry from here.
