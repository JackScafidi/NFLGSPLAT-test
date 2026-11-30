---
type: findings
topic: pose
notes: 22
---

# Pose

Each body's joints: 2D keypoints, triangulation, SMPL-X refits, priors and fine-tuned detectors.

Open the one note you need. "(corrected)" notes start with what was withdrawn and
where. Word counts are of the original text.

**Concepts:** [Pose](../Concepts/pose.md), [Player body](../Concepts/player-body.md), [Hands](../Concepts/hands.md), [Feet](../Concepts/feet.md), [Head](../Concepts/head.md), [Reprojection error](../Concepts/reprojection-error.md)
**Decisions:** [0006: Don't pair cameras by the regressor's body pose](../Decisions/0006-regressor-pose-is-not-a-pairing-cue.md)


**Before trying something:** [what was tried and did not work](pose/pose-did-not-work.md)

| Date | Note | Words |
| --- | --- | --- |
| 2026-09-07 | [The 42 % triangulation figure has a structural ceiling](pose/2026-09-07-the-42-triangulation-figure-has-a-structural-ceiling.md) | 145 |
| 2026-09-08 | [V15: the one-view bodies refit to the keypoints](pose/2026-09-08-v15-the-one-view-bodies-refit-to-the-keypoints.md) | 892 |
| 2026-09-08 | [V18: the two-view bodies shook; the fused refit damped](pose/2026-09-08-v18-the-two-view-bodies-shook-the-fused-refit-damped.md) | 312 |
| 2026-09-08 | [V19: the one-view fill-in popped at every triangulation gap](pose/2026-09-08-v19-the-one-view-fill-in-popped-at-every-triangulation-gap.md) | 362 |
| 2026-09-12 | [The two-view gate on the whole play (v35), and what it did not move](pose/2026-09-12-the-two-view-gate-on-the-whole-play-v35-and-what-it-did-not.md) | 1035 |
| 2026-09-12 | [The worst body-frame, and the two-view gate that caused it](pose/2026-09-12-the-worst-body-frame-and-the-two-view-gate-that-caused-it.md) | 944 |
| 2026-09-15 | [A stronger per-camera pose model (NLF): rejected](pose/2026-09-15-a-stronger-per-camera-pose-model-nlf-rejected.md) | 423 |
| 2026-09-15 | [Hard hinge bounds inside the fit: they win, then lose on one-view bodies](pose/2026-09-15-hard-hinge-bounds-inside-the-fit-they-win-then-lose-on-one.md) | 600 |
| 2026-09-16 | [Fit sweeps and knobs at the timeline's placement](pose/2026-09-16-fit-sweeps-and-knobs-at-the-timelines-placement.md) | 330 |
| 2026-09-16 | [Refit C, two-view with hard hinges, wins: v47 ships](pose/2026-09-16-refit-c-two-view-with-hard-hinges-wins-v47-ships.md) | 512 |
| 2026-09-16 | [Torso bounds, keyframe turns and the v49 recipe; spine box 20 denied](pose/2026-09-16-torso-bounds-keyframe-turns-and-the-v49-recipe-spine-box-20.md) | 858 |
| 2026-09-23 | [The 2D fine-tune: baseline, training, and the morning after](pose/2026-09-23-the-2d-fine-tune-baseline-training-and-the-morning-after.md) | 1420 |
| 2026-09-23 | [The in-filler, and the 2D fine-tune's labels](pose/2026-09-23-the-in-filler-and-the-2d-fine-tunes-labels.md) | 906 |
| 2026-09-23 | [The VPoser ruler over play 1](pose/2026-09-23-the-vposer-ruler-over-play-1.md) | 1028 |
| 2026-09-24 | [Knees straighter since v105: resolved, the sideline's bias (part 2)](pose/2026-09-24-knees-straighter-since-v105-resolved-the-sidelines-bias-part-2.md) (corrected) | 1329 |
| 2026-09-24 | [Knees straighter since v105: the hunt (part 1)](pose/2026-09-24-knees-straighter-since-v105-the-hunt-part-1.md) (corrected) | 1062 |
| 2026-09-24 | [Label rules reverted](pose/2026-09-24-label-rules-reverted.md) | 199 |
| 2026-09-24 | [The fine-tune's confidence head collapsed on the endzone](pose/2026-09-24-the-fine-tunes-confidence-head-collapsed-on-the-endzone.md) | 746 |
| 2026-09-24 | [The VPoser term in the fit, and pose_ft2 trained and gated](pose/2026-09-24-the-vposer-term-in-the-fit-and-pose-ft2-trained-and-gated.md) | 854 |
| 2026-09-25 | [ML status: VPoser in the fit re-measured (mixed, not shipped); the facing prior from BDB works](pose/2026-09-25-ml-status-vposer-in-the-fit-re-measured-mixed-not-shipped-the.md) | 359 |
| 2026-09-25 | [VPoser 0.005 (not shipped); a random film audit; the KC left line is still crossed in the endzone](pose/2026-09-25-vposer-0-005-not-shipped-a-random-film-audit-the-kc-left-line.md) | 799 |
| 2026-09-25 | [VPoser shift rejected; 05r's merged-box rule fixed (v116 rendering); the pipeline fits on ft2; gait vs lock; placement SURGES](pose/2026-09-25-vposer-shift-rejected-05rs-merged-box-rule-fixed-v116.md) | 586 |
