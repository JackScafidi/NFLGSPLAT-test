---
type: findings
date: 2026-06-23
subject: calibration-attempts
outcome: "partial: exact points, wrong names"
---

# Hash rows crossed with yard lines

**Outcome: partial: exact points, wrong names.**

## Tried

Fit the hash rows as lines and use where they cross the yard lines, in place of matching single ticks.

## Measured

- The crossings are geometrically exact, but only 6 of 18 fitted any plane on real frame 0 (median 61 px, worst 559 px).

## Learned

- The error was in the labels, not in the focal length: the 6.3e9 px focal was a symptom of inconsistent points.
- About 7 of 14 detected lines were not yard lines at all (number strokes, jersey scraps).

## In the code today (2026-11-30)

`field_identify.py` is still imported by `fuse_pretrained.py` and the diagnostics.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-23-hash-row-intersection-correspondences-design.md), [plan](../../Archive/specs-and-plans/2026-06-23-hash-row-intersection-correspondences.md)
- Commits: f447e56
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
