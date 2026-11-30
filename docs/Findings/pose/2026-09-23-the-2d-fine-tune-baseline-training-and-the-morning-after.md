---
type: findings
date: 2026-09-23
subject: pose
play: play 1 unless it says otherwise
---

# The 2D fine-tune: baseline, training, and the morning after

Moved word for word. [Pose](../pose.md) · part 14 of 14 of one long entry · [before](2026-09-23-the-vposer-ruler-over-play-1.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**2D fine-tune baseline (09h --score-only, the pretrained yolov8x-pose on the held-out frames of pose_ds; machine
~20:45):** endzone -- det n 1,285 pck10 0.991 / pck20 0.992 / 0.4 px (the labels ARE the detector there), fit_self
n 2,085 0.832 / 1.000 / 6.7 px, fit_cross n 2,435 0.008 / 0.483 / 20.4 px; sideline -- det n 971 0.969 / 0.978 /
0.5 px, fit_self n 6,164 0.971 / 0.994 / 2.7 px, fit_cross n 277 0.505 / 0.830 / 9.6 px. fit_cross is the target
class (labels the detector could not have produced, anchored by the other camera); on the endzone it sits 20 px off
the detector (the endzone's +8 px common mode is inside that number). The training run (30 epochs, imgsz 1920,
batch 2, backbone frozen 10 layers) starts when the GPU is free of the v107p probe render.
**Probe v107p (the shift row-gated by pose_support.json; 1,873 body-frames moved, 176 fully, mean 0.060 rad) on
film:** the back id 5 keeps his crouch (450-462 as v105: right). The sprinter id 9 (410-422) sits between v105 and
the ungated v106p: the lean eased, the RIGHT arm brought forward and bent, the LEFT arm still trailing back -- its
shoulder row read film-supported (elbow residual 1.5-8 px) because the detector's blurred elbow keypoint sat on the
flung-back position. Arm keypoints on a 100-px sprinter are the least reliable joints; next: per-row-class ramps
(arms 4 -> 10 px, legs 8 -> 16) or the keypoint confidence folded into the support.
Arm-ramp arm (row gate, arms 4 -> 10 px, body 8 -> 16; commit af6bf8a): 718 body-frames moved (5 fully), mean
0.036 rad; score p99 14.5 (the sprinter 18.7 at 416: his arms only part-freed, the elbow residual 1.5-8 px lands at
weights 0-0.7); keypoint resid 6.4 / 14.5; jitter p90 0.0608 / p99 0.180 (as the plain row gate; both better than
as drawn). The aggregate rulers cannot see one man's arms; the film can, after the GPU frees (the 2D fine-tune is
at epoch 5 / 30, ~75 min). The two threads meet there: the sprinter's flung arms are a DETECTOR error on blurred
arms (the fit followed it); if the fine-tune's cross-camera labels fix the arm keypoints, a re-detect + refit fixes
the fit itself and the shift has less to do.

**2D fine-tune trained (09h, 30 epochs in 40 min, imgsz 1920, batch 2, backbone frozen 10 layers; machine ~22:15):**
held-out frames, PCK@10 / median px, baseline -> fine-tuned -- endzone: det 99.1 -> 93.1 % / 0.4 -> 1.6 px,
fit_self 83.2 -> 90.4 % / 6.7 -> 4.4, fit_cross 0.8 -> 72.4 % / 20.4 -> 5.8; sideline: det 96.9 -> 93.0 % / 0.5 -> 1.5,
fit_self 97.1 -> 96.3 % / 2.7 -> 2.2, fit_cross 50.5 -> 85.8 % / 9.6 -> 3.9. The target class (labels the detector
could not have produced) moves from 20 to 6 px on the endzone; "det" slips 1-1.5 px because those labels ARE the old
detector's points. Caveat: the held-out frames are frames of the same play (same men, light, camera), so this is
the fit's own projection learned back in part; the honest test is downstream: re-detect on the play copy
(`05m --weights pose_ft/train/weights/best.pt`) -> triangulate -> refit (05f, 05p same-keys merge, the v100 recipe)
-> 09d / 07l / VPoser rulers + the film (the sprinter's arms at 414-418 first). Weights: pose_ft/train/weights/best.pt.
Re-detect on the copy with the fine-tuned weights (05m, imgsz 1920): sideline 14,129 detections matched / 918
unmatched, endzone 11,527 / 676, 25,656 person-frames (the live detector's table kept as keypoints_2d.parquet.v105).
05n on them: 29 players triangulated, valid joints 52 % of all / 77 % of the COCO-observable, median reprojection
1.2 px. The downstream chain (`$S/copy_ft_chain.sh`: 05f two-view refit -> the live cache's records replaced on their
own keys (`$S/merge_samekeys.py`) -> 05p one-view refit merged on its keys -> loader rulers, 09d, VPoser scores) is
running on the copy; the arm-ramp gated shift probe render v108p on the GPU beside it.
**Probe v108p (row-gated shift with the arm ramps 4 -> 10 px; 1,903 body-frames moved, 176 fully, mean 0.062 rad)
on film:** as v107p to the eye -- the sprinter's lean eased and his right arm carried forward, the left arm still
trailing (its blurred elbow keypoint at 1.5-8 px still reads as partial support); the back's crouch kept; the whole
scene at 450 / 500 / 562 unchanged. The gated shift is a mild, safe improvement; whether it ships waits for the
fine-tuned detector's refit (running on the copy): if the new arm keypoints put the sprinter right in the fit
itself, the shift has less to do and its gate reads truer support.
PAUSE (user powering off, machine ~21:50): the fine-tune downstream chain on the copy was at the 05p one-view refit
(05n done: 1.2 px median reprojection; 05f done; same-keys merge done: 5,885 base records, 2,361 replaced, 2,411 new
records outside the base keys left out -> play_copy/poses_refit_step.json). ON RESUME: rerun only the tail --
  05p: `python scripts/05p_refit_mono.py --play-dir play_copy --refit play_copy/poses_refit_step.json --out play_copy/poses_refit.json`
  then the rest of `$S/copy_ft_chain.sh` from "loader rulers" on (probe_copy 9 5 0, the joints export + 09d, prior_ab arm A on the copy);
  then the film: a sideline-view render of the copy (launch_view with P=play_copy) and strips of the sprinter id 9
  at 410-422 against v105. Decide: port the fine-tuned keypoints (05m on play_001 with pose_ft/train/weights/best.pt +
  the same recipe) and ship the row-gated VPoser shift (pose_prior.SHIFT True) on the film's say. Repo at 2bc0484.

**Resume (2026-09-24 morning). The fine-tune chain had finished before the power-off.** On the copy: 05f two-view
refit 29 players / 458 frames, median joint rms 0.050 m; same-keys merge 2,361 of 5,885 records replaced; 05p
one-view refit 2,647 / 2,647 frames on 48 players, reprojection median 15.0 -> 2.1 px (against the fine-tuned
keypoints). POSE rulers (09d on the export, 395-607): hinge jerk 9 (L leg 1, R leg 5, R arm 3; v105 5), sideways
bends none listed, trunk 2 (id 9 -- the sprinter's lean); VPoser score p50 / p90 / p99 3.71 / 5.67 / 9.47 (v105 4.22 /
6.71 / 15.9), over 8.0 2.8 % (6.8 %), the sprinter's 414-418 out of the tail (his worst now 15 at 395-397); jitter
p90 0.0553 (0.0644) / p99 0.214 (0.185). But the PLACEMENT broke: loader steps 6 / hops 2 / census 0.465 (live 2 /
0 / 0.16), vanishings 395 frames (17 gone 424-607, 167 421-607, 4 474-519): the loader reads keypoints_2d.parquet
for ankle anchoring, the twin rays and the depth snap, and its rules were tuned on the old detector's points (the
corrected-camera story again). So the split: the fine-tuned keypoints feed the FIT only; the loader keeps the live
table. On the copy: keypoints_2d.parquet <- .v105 (the fine-tuned table kept as keypoints_2d_ft.parquet), the new
poses_refit.json kept; rulers + the film again.
**VPoser inside the fit built (commit df9bd77):** Mono2DConfig / SMPLXFitConfig.vposer_weight (0 = off), the residual
sqrt(w) * z(body_pose) next to the L2 prior; the encoder re-implemented in numpy (pose_prior.NumpyEncoder, 1e-4 of
torch) so the numeric Jacobian is cheap; 05p / 05f --vposer-weight. Test: an implausible target fitted with the term
scores lower on VPoser within 3 px of the plain fit. Two 05p arms on the copy (the fine-tuned keypoints, base
poses_refit_step.json): --vposer-weight 0.003 -> poses_refit_vp0.003.json, 0.01 -> poses_refit_vp0.01.json; each then
measured by swapping it in as the copy's poses_refit.json for the loader rulers, 09d and the VPoser scores
(`$S/rulers_for_refit.sh FILE TAG`). Units: the reprojection residual is px / 10, the L2 prior sqrt(0.02) * |bp|
(~0.3), a normal pose's latent norm 4-6 -> w 0.003-0.01 pulls about as hard as the L2.
**The fine-tuned fit on film (the copy's sideline-view render `vft`, fine-tuned poses + the live keypoint table for
the loader):** the sprinter id 9 at 410-422 is an UPRIGHT sprint with both arms bent and pumping -- the film's man;
v105 had him at 60 deg with the arms flung back and the VPoser shift probes fixed only one arm. The fit itself is
right now: the detector was the error. The back id 5 keeps his crouch. Loader rulers with the split tables: steps
2 / hops 0 but census 0.385 (live 0.16), vanish 211 (167 421-607 -- the KC-kit fragment admitted again, as under the
corrected camera; 17 475-490; 171 600-607); 09d hinge jerk 10 (v105 5), trunk 2 (id 9). Per-frame census diff next:
which ids the copy draws that live does not.
