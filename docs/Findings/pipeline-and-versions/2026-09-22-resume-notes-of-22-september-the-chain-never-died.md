---
type: findings
date: 2026-09-22
subject: pipeline-and-versions
play: play 1 unless it says otherwise
---

# Resume notes of 22 September: the chain never died

Moved word for word. [Pipeline runs and versions](../pipeline-and-versions.md) · part 4 of 14 of one long entry · [before](../motion/2026-09-22-the-gates-verdict-and-the-blends-cost.md) · [after](2026-09-22-v97-and-v98.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**RESUME HERE (power-off ~20:00, 2026-09-22).** Running when the machine went off: the v96 render chain
(`$S/chain_v96.sh`, log `$S/chain_v96.log`; relaunch with `nohup bash "$S/chain_v96.sh" > "$S/chain_v96.log" 2>&1 &`
-- Git Bash has no setsid; 08y/08x/dump/07l re-run, the render skips existing PNGs in render_hifi_v96). Then review:
catch_check strips, both blends, the 09d rulers on the render's own joints, the viewer (Version 13 already has the v96
joints). Then snapshot: MEMORY.md index still says v95 = current best.
The link finder (scripts/09e_contact_links.py, tracking/contact_links.py, tests) is committed. On the live tables it
proposes 4 links; the film says: 19 <- 162 = fragments of the snap pile, NOT a man (do not fold); 167 <- 139/153 = the
KC lineman on the pile, unverified; 1 <- 4 (track 45 from 528) = ONE man but the finder's DIRECTION is backwards --
the white Raven engaged with KC 65 (id 76) is id 4 at 412-442 and from 528 (sideline t45, endzone t45/t136 440-506
at the same spot), while id 1's sideline rows 500-526 (t45 <= 520, t40 522-526, h 70-116, y 3.7-4.9 = a metre across
from 4's y 2.5) are on him too; id 1's own track 40 runs 440-494 upfield (y 5-6.6) and the endzone's t112 (524-536,
y 2.4) sits on 4's spot. Likely fix (measure on a copy first, `data/.../play_copy` has the finder's own 1 <- 4 fold
applied -- rerun the copy from live before trying the reverse): give id 1's sideline rows 500-527 to id 4
(`08z --keep 4 --drop 1 --cam sideline --track-id 45 --frames 500 520`, `... --track-id 40 --frames 522 527`) and
the endzone t112 to 4, then look at where the real Ojabo (1) is after 494 on the film. Finder improvement to make:
when the born id has older rows or an other-camera presence at the spot, fold the dying id's TAIL into the born id
instead (a `direction` field), and never propose pairs whose death box is a merged pile box (h > 1.4x the track's
median height).
The copy trial of the finder's 1 <- 4 (track 45 from 528) measured: census 0.16 -> 0.43, id 4 vanishes 502-607 (106
frames), steps 2 / hops 0 -- REJECTED by the ruler as by the film (28th correction that lost). v96 chain reached the
render (loader rulers on v96: steps 2, hops 0, census 0.16; 1 frame rendered) when the machine went off.

**Resumed (2026-09-22 ~21:45): the chain never died** -- the pause left the machine on; the hifi 720 finished 21:14, the
sideline blend/sbs 21:33, the endzone view is running. v96 film review (catch_check on the sideline blend): whole-field
420/500/580 counts and spots right; the receiver's contact 482-500 PLACED right (one red man, one white, no spawn) but
DRAWN LYING FLAT at 486-496 (neck-pelvis tilt 37 -> 90 -> 40 deg, the film has him upright and running); the catch
556-568 and the throw 528-532 right; the tackle 598-606 at the film's spot. Cause of the flat body: the pose caches
keep records for frames whose boxes were dropped or folded away after the fit -- id 9 has a regressor record at 488
(the merged two-man box I dropped) and a refit at 494 (track 77's first, wide box), the timeline interpolates through
them. Rule under test, alone: timeline.DROP_UNBOXED_POSES (a record whose (frame, id) has no tracks row in either
camera is dropped before interpolation), measured on the joints (tilt at 486-496, 09d) and the loader rulers.
Finder re-run with the two rules: 19 <- 162 REJECT (pile box h 201 vs 126), 1 <- 4 DIRECTION? (4 seen 53 frames in the
endzone before the death), 167 <- 139 / 153 still LINK (167 is itself a pile id at the KC line, 412's box h 206;
unverified, not applied).
DROP_UNBOXED_POSES measured alone: 812 records dropped; loader rulers unchanged (2 / 0 / 0.16); id 9's tilt at 486-496
51-94 -> 32-40 deg; bodies past 70 deg in the window 3 -> 2 (6 at 492, 15 at 576 remain: their rows exist); 09d 14 -> 12.
ADOPTED (default True). v97 = v96 tables + this rule, chain to launch when v96's endzone view finishes.
v96 endzone blend (frames ~489 and ~565): bodies on the film's men in depth, the pocket and the collapsed pocket both
right. v96 review complete: one defect (the receiver flat 486-496), fixed by DROP_UNBOXED_POSES; a second pose class
under test alone: DROP_MERGED_BOX_POSES (a record fitted on a sideline box over 1.3x the id's median height or 1.6x
its width is dropped; the defender 6 at 490-492 leans 84 deg on such a record): 199 records dropped, loader rulers
unchanged (2 / 0 / 0.16); joints export pending. v97 = v96 tables + both rules once measured.
DROP_MERGED_BOX_POSES measured alone (on top of the no-box rule): 09d jerk 12 -> 10, sideways legs 6.8 -> 6.4 / 4.6 -> 4.2 %,
arms 5.8 -> 5.6 / 11.2 -> 11.3 %; the trunk ruler UNCHANGED (6 at 490-492 84 deg, 15 at 574-576): the defender's last
own box (h 116 vs his median) is under the 1.3x ratio, so his record survives -- a different mechanism, open. Kept
(small net gain, rulers unmoved). v97 chain launched ~22:40 (v96 tables + both pose rules).
The defender's lean (6, 84 deg at 490-492) explained: no refit records for him there, only the one-view regressor's at
488 and 494, but the tilt limit is chosen PER PLAYER from his first record's source ("fused" -> 60 deg) so a one-view
record in a pile gets the two-view allowance. timeline.TILT_LIMIT_PER_FRAME (the nearest keyframe's source per frame)
built and unit-tested, default OFF while v97 renders (the chain re-imports the modules per stage); measured alone in
flight (joints export + loader rulers via with_flag).
TILT_LIMIT_PER_FRAME measured alone (with_flag, v96 tables + both pose rules): trunk past 70 deg 4 -> 0 body-frames (6 at
490-492 and 15 at 574-576 both clamped to the one-view limit their records deserve), 09d jerk 10 -> 10, sideways
unchanged, loader rulers unchanged (2 / 0 / 0.16). ADOPT after the v97 chain finishes (the chain re-imports the
modules per stage; flipping now would mix rules inside v97). Then v98 = v97 + this, or fold it into the next render.
A yaw ruler tried and found CONFOUNDED: for bodies over 3 m/s the fitted facing (up x (R shoulder - L shoulder)) is over
45 deg off the run direction on 61 % of 1,236 body-frames and past 90 on 35 % -- but the worst ids are the backpedalling
defenders (6, 0, 30, 5, 3, 2) and the motion man (9, who runs across while facing the ball): real. A facing ruler needs
the film's own evidence (the endzone camera sees the numbers) or the 2D keypoints' left/right; the FPV yaw stays with
the viewer's play-derived gaze for now.
