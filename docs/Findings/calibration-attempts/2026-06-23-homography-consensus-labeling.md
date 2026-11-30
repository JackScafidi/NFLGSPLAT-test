---
type: findings
date: 2026-06-23
subject: calibration-attempts
outcome: "worked on clean frames only"
---

# Labelling lines by homography consensus

**Outcome: worked on clean frames only.**

## Tried

Try labellings, score each by how many points agree on one homography, and reject noise lines.

## Measured

- Solved labelling on clean frames; fragile under heavy occlusion (spec of 2026-06-26).
- In-band residual 1.31 px, yet the projected grid drifted off the paint away from the hash marks.

## Learned

- Points inside a strip 12 % as wide as the field fit well along it and wrongly across it. A small residual is not proof of a right camera.
- Judge a camera by its overlay on the whole field.

## In the code today (2026-11-30)

`field_homography.py` is imported by `field_identify.py`.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-23-homography-consensus-labeling-design.md), [plan](../../Archive/specs-and-plans/2026-06-23-homography-consensus-labeling.md)
- Commits: 1e5c28f
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
