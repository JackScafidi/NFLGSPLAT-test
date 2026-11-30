---
type: findings
date: 2026-07-04
subject: calibration-attempts
outcome: "worked per frame; assembly failed"
---

# A pretrained model names the lines, classical vision measures them

**Outcome: worked per frame; assembly failed.**

## Tried

Use a public Roboflow keypoint model for which line is which, and repaired line detection for where it is.

## Measured

- The model named yard lines on 16 of 20 sampled frames and never swapped two (a swap would read about 76 px; residuals were 1 to 3 px). Its points are 3 to 30 px off the paint.
- Per-frame homographies were excellent (0.1 to 1.3 px median), but per-frame cameras jumped from 0.5 to 20-140 px between neighbouring frames.

## Learned

- Identity and geometry can come from different sources.
- `_merge_collinear` had been flattening slanted lines to vertical.
- A yard line mislabelled by 5 yards moves the whole frame 4.57 m with a perfect residual.

## In the code today (2026-11-30)

`fuse_pretrained.py` and `roboflow_kps.py` remain, reached from `run_autocalib.py` and `diag_pretrained.py`.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-04-pretrained-hybrid-field-registration-design.md), [plan](../../Archive/specs-and-plans/2026-07-04-pretrained-hybrid-field-registration.md)
- Commits: fda42ad
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
