---
type: findings
date: 2026-09-23
subject: pose
play: play 1 unless it says otherwise
---

# The in-filler, and the 2D fine-tune's labels

Moved word for word. [Pose](../pose.md) · part 6 of 14 of one long entry · [before](../pipeline-and-versions/2026-09-22-v97-and-v98.md) · [after](../cameras-and-sync/2026-09-23-the-refined-endzone-camera-downstream-v99-not-ported.md) · [untouched original](../../Archive/findings-2026-09/render-and-viewer.md)

**In-filler built (2026-09-23 01:40, pose/infill.py, scripts/09f_infill.py, tests/test_infill.py).** Three synthetic
lessons, each measured: predict the correction over SLERP (rows outright lost 2.8 vs 1.1 deg); zero-init head +
validation early stopping (epoch 0 = SLERP); every unsure row reads as its SLERP fill in the input (3.7 vs 1.5 with true
values leaking as context); masks hide a LIMB over a run (single-joint masks taught a same-keyframe shortcut, 1.5 vs
1.45). Synthetic now: never worse on a 2-keyframe hole, better over an 8-keyframe hole on a curved stride. NEXT: the
play run (`PYS scripts/09f_infill.py --play-dir P --lo 395 --hi 607`) after v99, then the timeline hook only if the
hold-out ruler wins on the arms.
In-filler on the PLAY (395-607, 35 players, 1,633 keyframes, 34,293 rows: 13,833 sure, 423 unsure = 1.2 %): held-out
sure rows 527, model 10.2 deg mean / 22.7 p90 vs SLERP 5.9 / 15.1; arms 5.3 vs 4.0, legs 21.2 vs 10.2. LOST -- and the
early-stopping guard let it (best epoch 18): windows of neighbouring keyframes overlap on 8 of 9, so a per-window
validation split was a near copy of training. Validation now by player; one honest rerun, then the verdict.
In-filler VERDICT (player-wise validation): best epoch 0 -- the model is SLERP: 5.85 / 15.1 on 527 held-out rows, arms
3.95 = 3.95, legs 10.15 = 10.15. Unsure rows 423 of 34,293 (1.2 %), 196 runs, p50 1 keyframe, p90 4, max 16; L arm 260,
R arm 131, legs 32. Unseen joints are NOT the odd-arm mechanism. Code kept (hook off). NEXT: the 2D keypoint fine-tune
on two-view-consistent pseudo-labels (the label builder first, with its own hold-out ruler).

**2D fine-tune, step 1 (2026-09-23 ~02:40): pose/pseudo_labels.py + scripts/09g_pose_labels.py + tests.** Labels = the
fused fit's joints reprojected where a camera anchors them (conf >= 0.5 within 12 px); fit_cross (anchored only by
the other camera) is the new signal; det where only the detector is confident; unlabelled otherwise. Dataset under
<play-dir>/pose_ds (gitignored): every 5th sideline frame + its endzone frame = val. Building for play 1 now; the
counts (how many fit_cross labels, where) decide whether there is enough new signal to train on.
Dataset built (play 1, 214-616 stride 2, the cache's own keyframes -- a range from the odd 215 had missed every fit):
395 images (317 train / 78 val), 9,298 instances, 85,204 keypoint slots: fit_self 48.5 %, fit_cross 16.3 % (13,858:
endzone 12,382, sideline 1,476 -- the endzone detector is the weak one at 88 m; the sideline gets ~120 cross labels per
joint), det 13.4 %, unlabelled 21.8 %. 165 MB under <play-dir>/pose_ds (gitignored). scripts/09h_finetune_pose.py
written: baseline score, ultralytics fine-tune (freeze 10, imgsz 1920, batch 2, no mosaic), fine-tuned score by source.
Baseline detector vs the held-out labels (val frames): sideline det/fit_self PCK@10 100 / 98 %, median 0 / 2.5 px;
sideline fit_cross (n 281, detector conf 0.33) PCK@10 51 %, median 9.5 px -- the genuine unsure cases. ENDZONE fit_cross
(n 2,408, detector conf 0.90!) PCK@10 0.6 %, median 20 px: the endzone detector is confident and the fit disagrees by
20 px (~0.5 m at 88 m). Suspect: the endzone camera's depth wander, not the detector -- measuring the residual's
per-frame common mode before any training; a label rule change follows (the fit must never override a confident
detection in its own camera).
Residual fit - detection on confident joints (all frames): ENDZONE norm p50 12.7 px, per-frame COMMON MODE |du| 3.3 /
|dv| 8.0 px (p90 14), within-frame MAD 5-6 px, worst on hips (17 px) and shoulders; SIDELINE common mode 0.1 / 0.3 px,
MAD 1.0 / 1.7, norm 2.5 px. The endzone camera is off per frame (its known depth wander seen from the fit's side); the
fused refit is fitted against it. So the 2D fine-tune's endzone labels are camera error and the order changes: refine
the endzone camera per frame from the bodies (the sideline-anchored fit as 3D landmarks), refit, measure the residual
and 09d, THEN the fine-tune with clean labels.
The endzone common mode is SMOOTH in time (frame-to-frame p50 0.9 px, +3 to +18 px over the play) and grows with image
row: dv 3.9 px at the far end (rows < 400), 9.5, 12.4, 30 px at the near end (rows > 800) -- a per-frame zoom / depth
error of the endzone camera, not a tilt. Plan: scripts/09i_refine_endzone.py -- per frame, a 5-parameter correction
(small rotation, depth along the axis, focal scale) of the endzone pose fitted to the sideline-anchored 3D joints
against the confident endzone detections, smoothed over frames; then on a COPY: cameras_refined -> 05f refit -> the
residual, the loader rulers, 09d, the endzone blend.
09i first solve (5 params, unbounded): residual 13.4 -> 9.8 px p50 (p90 24.5 -> 14.8) with degenerate parameters (depth
shift to thousands of metres; depth along the axis and focal scale are collinear at 88 m). Bounded models compared next.
09i bounded models (residual p50 / p90 px, before 13.4 / 24.5): rot+focal 9.8 / 14.0; rot+depth 9.9 / 13.7 (dz p50 +0.45 m
= the known endzone depth bias); rot+height+depth 8.8 / 13.1 (dy at the -3 m bound on some frames). All at the endzone
detector's scatter floor. CARRY rot+depth ($S/cam_rot_depth.npz) downstream on a fresh copy after v99: cameras.npz
swapped -> 05n triangulate -> 05f refit -> loader rulers on the copy + joints export (09d, tilt) + the residual again.
