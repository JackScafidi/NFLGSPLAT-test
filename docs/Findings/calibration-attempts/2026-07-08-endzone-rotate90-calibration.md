---
type: findings
date: 2026-07-08
subject: calibration-attempts
outcome: "failed on coverage"
---

# Endzone camera: rotate the view by 90 degrees

**Outcome: failed on coverage.**

## Tried

Turn endzone frames so yard lines stand up and the sideline machinery can run unchanged.

## Measured

- The rotation is proven correct, and a behind-endzone camera was found on real footage.
- Only 11 of 1302 frames were usable. The pretrained model named keypoints on 134 of 1302 endzone frames, against 1086 on the sideline.

## Learned

- The endzone view sees the painted numbers edge-on, so yard lines can hardly be named from it.

## In the code today (2026-11-30)

`view_rotation.py` is imported by `joint_solve.py` and `cross_cam_calib.py`.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-08-endzone-rotate90-calibration-design.md), [plan](../../Archive/specs-and-plans/2026-07-08-endzone-rotate90-calibration.md)
- Commits: 922b7d8
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
