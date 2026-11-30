---
type: findings
date: 2026-09-18
subject: ball-and-play-events
play: play 1 unless it says otherwise
---

# v72, v73, and the ball read off the film

Moved word for word. [Ball and play events](../ball-and-play-events.md) · part 2 of 8 of one long entry · [before](2026-09-18-the-ball-went-to-the-wrong-man-receiver-77-and-the-touchdown.md) · [after](../cameras-and-sync/2026-09-18-the-endzone-camera-wanders-in-depth-the-per-frame-veto.md) · [untouched original](../../Archive/findings-2026-09/ball-and-play-events.md)

**v72 delivered and checked against the film (18:10 machine clock).** diag/play_001_v72_hifi_720.mp4 (the
follow-camera clip, 215-615), diag/play_001_v72_sideline_blend.mp4 / _sideline_sbs.mp4 / _endzone_blend.mp4 (the
blend launchers now cut the footage to play_end.json's own frames, so the streams are aligned). The check that
matters, diag/catch/catch_check_v72.png (film | render from the sideline camera's pose | blend at 528, 544, 556,
562, 570, 590, 606, 614): the receiver's avatar sits on the film's receiver from the route through the catch to
the pile, the rendered ball is beside him at 556 and in his hands from 562, the tackle forms on the film's spot.
The endzone camera (diag/catch/ez_catch_v72.png, the depth axis) shows the film's receiver wearing 83 -- Noah
Gray, the id the fold named -- with the avatar half a body-width to his left at 556 and on him by 570; the ball
in the film's air at 556 and in his hands at 562 where the render puts it. Render strips (review_v72/strips):
the flight 540-556, the reach and catch 560-562, the carry, the wrap at 584-606. One flaw seen and fixed for
v73: at the down frame the ball dropped to the turf beside the still-standing held body (08y wrote GROUND_Z on
"down") and read as a fumble; 08y now keeps the holder and the carry height on held and down frames (05k draws
the ball between the holder's wrists). Known and open: the pile is drawn standing (the detector loses the men on
the ground, so the last standing pose is held; a lying pose for a tackled carrier is new work); the ball renders
dark from the endzone pose (lighting), fine from the follow camera.

**A fourth fragment of the receiver before the snap.** 74 is drawn 213-380 from the endzone track alone, then
vanishes 381-393: id 39 (sideline 384-408, named "Bryan Cook" by a jersey vote) stands on his exact spot and the
dedupe rightly keeps the sideline-backed body -- 39 is Noah Gray's sideline fragment before his own sideline track
begins at 421 (the "odd id 39" of the census note above). 167 (411-420) is a merged two-man box (207 px tall) and
41 a 23 px speck; neither is folded. v73 chain (scratchpad/chain_v73.sh, running): 08z --keep 74 --drop 39, 08y
with --snap 395 (play_end's snap moved 393 -> 395 after the first fold), 08x, render + both blends.

**The ball read off the film (18:35 machine clock): scripts/09a_ball_in_film.py, nfl_gsplat/tracking/ball_film.py.**
The hypothesis: the ball in flight is a 10-20 px blob that moves against the camera-compensated background,
outside every player's box, along a near-straight image line. Tested on the raw sideline frames 500-615:
per frame pair an ECC affine alignment (the pan is 3-6 px a frame), absolute difference, threshold 28, blobs
of 8-120 px outside the dilated boxes and the graphics -- the ball shows on 7 of the 36 flight frames
(539, 550-558; behind the pocket's boxes and at the hands it is inside a box and invisible to this). A RANSAC
line grown along a quadratic through them, kept only when dense (a third of its span seen, no gap over 12
frames) and anchored in a box at each end (a far-field runner without a box beat the real flight on inliers
alone; a junk line through blobs 80 frames apart scored 7), then walked into the boxes: leaves 79 at 530,
enters 74 at 562 with 55's box on the same point (the passer's teammate is the receiver). Sheet:
diag/catch/ball_in_film_v73.png (the fitted track over the film 528-564). Against the corrected ball.json:
release, catch and receiver AGREE. Against the day-old wrong one (ball_v62.json, --ball): "receiver DISAGREES:
the film's flight enters id 74, ball.json says 77; at 583 the receiver typed is 270 px from the track; catch
DISAGREES (562 vs 583)". That is the check the pipeline lacked; it runs from the boxes and the film alone.
Next: 08y --from-film takes its inputs from 09a's ball_film.json so the hand-typing goes away.

**v73 note.** The v73 render (chain_v73.sh) loaded 05k after the tackle edit landed, so v73 = the fold of 39
+ the ball kept in the carrier's hands on the down frames + the CARRIER's fall (render/tackle.py); the
tacklers' fall (the other-team bodies within 1.5 m of him on the down frame fall onto him, committed in
ecf91d8 with the carrier's) is v74. Both chains are queued after the v72 blends, each with its blends.

**v73 delivered (18:50 machine clock).** diag/play_001_v73_hifi_720.mp4 (215-615). = v72 + the pre-snap fragment 39
folded into the receiver (he is now drawn in the formation through the snap, review_v73/strips/render_74_f380.png)
+ 08y at snap 395 + the ball kept in the carrier's hands on the down frames + the carrier's fall (render/tackle.py:
600-607 he pitches forward and lies face down along the way he ran, the run sheet at 610-614 shows him on the turf
under two standing tacklers). Rulers on the play window 395-607 (07l v73, gait on): live steps 5, hops 0, census
1.25 (KC 11.41 / BAL 10.80), root jitter p99 0.069, joints jitter p99 0.37, planted 19 %. A probe of the fallen
carrier (scratchpad/probe_fall_ball.py: the hold weight stays 1 through 615, pelvis 0.33 m, wrists 0.05 m) puts the
ball between his wrists on the turf under his chest -- out of sight under the body, as under a real pile; the
brown patch beside the yellow marker on the 608-614 strip is a tackler's hands, not the ball. v74 (queued after
v73's blends) adds the tacklers' fall onto him (28 and 55 stand 0.1 and 0.5 m from him on the down frame).
