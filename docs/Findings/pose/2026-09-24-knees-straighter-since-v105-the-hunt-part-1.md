---
type: findings
date: 2026-09-24
subject: pose
play: play 1 unless it says otherwise
---

# Knees straighter since v105: the hunt (part 1)

> **Corrected later:** the straighter knees are right; the sideline's own bias made them look wrong. See [Knees straighter since v105: resolved, the sideline's bias (part 2)](2026-09-24-knees-straighter-since-v105-resolved-the-sidelines-bias-part-2.md).

Moved word for word. [Pose](../pose.md) · part 5 of 6 of one long entry · [before](../motion/2026-09-24-the-sprinters-jitter-located-v107.md) · [after](2026-09-24-knees-straighter-since-v105-resolved-the-sidelines-bias-part-2.md) · [untouched original](../../Archive/findings-2026-09/pose.md)

**10:20 -- a systematic knee straightening since v105 (the fine-tuned fit).** Joints exports, play window, 22 ids
with 106 body-frames each: mean knee flexion 124.9 -> 131.6 deg, p25 110.6 -> 118.3, pelvis height 0.910 -> 0.932
m; 12 of 22 ids straighter by more than 5 deg, none more bent: Oweh 15 +15.6, the quarterback 80 +15.4, Noah Gray 74
+15.0, Taylor 12 +13.0, Hamilton 28 +12.1, Suamataia 37 +11.2, Trey Smith 76 +10.9, Humphrey 204 +9.0. The planted
share slid 12.4 -> 11.1 -> 10.5 % and the sideways-leg share fell with it. Suspect: self-training drift -- the
pseudo-labels are the fit's own reprojections (its L2 prior pulls toward straight legs where the keypoints are
weak), the fine-tuned detector learned them, the refit followed. The film decides: strips of 12, 80, 74, 15
(v105 vs v107). If v105's bent knees are the film's, the drift is a regression the sprinter's win hid; the fix
would be labels only where the joint is ANCHORED in both cameras (fit_cross and two-view fit_self), never a
one-view fit's leg.
Film on the knee drift (strips v105 vs v107): the quarterback 80 in the pocket at 480-500 stands with the legs
spread straight in v107 where the film has an athletic bent-knee base (v105 closer, if a touch over-bent); Oweh
15 rushing at 440-460 stands taller in v107 than the film's low drive (v105 closer); Taylor 12 in his pass set
and the receiver 74 read as a wash in stills. A mild, consistent regression across the engaged and pocket men,
hidden behind the sprinter's win. Hypothesis: AGREE_PX 12 lets the fit's projection REPLACE a confident detection
in its own camera (fit_self), so the label inherits the fit's prior (straighter legs) by up to 12 px, the detector
learns it, the refit follows -- a self-training loop. Measuring the fit-minus-detector offset at the knees in the
fit_self labels; if it points toward the hip-ankle line, the fix is: a confident detection in its own camera is
the label (det), the fit only labels what the other camera anchors (fit_cross).
**Measured (10:45):** in pose_ds2's labels, fit_self knees sit toward the hip-ankle line by +1.1 px mean (sideline,
73 % of them) and +1.7 (endzone, 66 %); hips +1.7/+3.2 px lower, knees and ankles 1-2 px higher on the sideline;
|fit - det| p50 2.5-4.4 px. Small per round, amplified by the refit's prior on the new keypoints. Jogging-band
ruler (jog_ab, v105 vs v107): the lock finds MORE stances on v107 (32 vs 27; band planted with the lock 0.20 vs
0.17), so the 07l planted slide is not the band's. FIX: pseudo_labels.SELF_LABEL "det" -- a joint anchored in its
own camera takes the detector's point (source tag fit_self kept); the fit labels only what the other camera
anchors. Dataset pose_ds3 rebuilding, pose_ft3 retraining after the v107 chain frees the GPU ($S/ds3_train.log),
then the copy chain and film ($S/after_train3.log: ft3_chain -> ft3_film against v107). The knee mean (124.9 v105
/ 131.6 v107) is the ruler for it, with the planted share, jerk, jitter, VPoser and the film of 80 / 15 / 9.
**Two mistakes on the way (11:05):** (1) the derived ds3 script broke at the training step (a wait loop pasted into
an echo string; `n: unbound variable`), the gate had passed. (2) Worse: 09g reads <play-dir>/poses_refit.json, which
is now the PORTED ft2 fit -- so pose_ds3's labels (fit_cross 11,811 vs 13,841, det 36,699 vs 33,621) came from the
already-drifted fit: a second generation of the same loop, not a fair test of the label rule. 09g gained --refit;
pose_ds3 rebuilt from poses_refit.json.v105 (the pretrained fit) so the ONLY change against pose_ds2 is
SELF_LABEL det; then pose_ft3 ($S/train3.sh -> ds3_train.log). Lesson for the next-play recipe: the label
builder must reproject the fit of the PRETRAINED detector; never re-label from a fine-tuned fit.
**pose_ft3 (12:00; labels: own-camera-anchored joints = the detector's point, from the v105 fit):** held-out
PCK@10 pretrained -> fine-tuned (ft2 in brackets): endzone fit_cross 0.7 -> 54.2 % (66.1), 20.4 -> 9.3 px; sideline
fit_cross 50.7 -> 83.3 (87.5); endzone det 99.3 -> 89.4 (90.8); fit_self 99.8 -> 90.4 (now a detector-point class).
Smaller fit_cross gains are expected (the model no longer learns the fit's own-camera projections, and fit_cross
labels are fit projections too). Confidence gate PASS: endzone 9,392 body-frames >= 0.3 (pretrained 9,306), body
joints 0.96-1.00. The copy chain runs; the knee ruler ($S/knee_ruler.py on joints_lkft3 vs v105/v107) and the
film of 80 / 15 / 9 / 5 decide.
**12:40 -- the label-rule hypothesis is FALSIFIED.** lkft3 (pose_ft3's fit on the live keys): steps 2 / hops 0 /
census 0.16; jerk 4; VPoser p99 18.3 (the sprinter at 416/442, 23); jitter p90/p99 0.0610/0.212; knee mean 132.2
deg -- the same straightening as v107 (131.6; v105 124.9): 15 of 22 ids straighter by > 5 deg against v105, and
against v107 only 139 moved (+8.7). The own-camera label rule was not the cause. Measuring the DETECTORS
themselves (ft2, ft3 vs pretrained, confident knees, per camera): is the fine-tuned knee displaced toward the
hip-ankle line? If yes on the endzone, the carrier is fit_cross (the fit's leg projected into the other camera:
a one-camera anchor leaves the knee free along the viewing ray and the fit's prior straightens it), and the fix is
fit_cross for the ARMS only (the original target: the sprinter's flung arms), never the legs.
**Detector-level measurement (12:50):** confident knees, fine-tuned vs pretrained, displacement toward the
hip-ankle line: ft2 sideline +1.3 px (72 % of knees), endzone +2.9; ft3 sideline +0.5 (57 %), endzone +2.6. The
own-camera rule fixed most of the sideline drift and none of the endzone's, where the labels are fit_cross (12,364
of 13,841 slots) -- the fit's leg projected into the camera that did not anchor it, straightened by the prior along
the anchoring camera's ray. FIX (commit): pseudo_labels.CROSS_JOINTS = the arms (COCO 5-10); the legs are the
detector's own point or nothing. pose_ds4 from the v105 cache, pose_ft4, the copy chain, the knee ruler and the
film ($S/ds4_train.log, $S/after_train4.log). Expected: knee mean back near 125 with the sprinter's arms kept.
pose_ds4 (13:10; arms-only fit_cross, own-camera det, from the v105 cache): slots 114,971; det 40,078 (34.9 %),
fit_self 41,196, fit_cross 6,791 (5.9 %; endzone 5,475, sideline 1,316; joints 5-10 only), none 26,906; gate PASS;
pose_ft4 training. The legs are now the pretrained detector's own points everywhere.
