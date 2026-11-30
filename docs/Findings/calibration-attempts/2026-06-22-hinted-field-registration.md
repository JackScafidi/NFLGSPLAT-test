---
type: findings
date: 2026-06-22
subject: calibration-attempts
outcome: "failed: wrong labels"
---

# One yardage hint per play

**Outcome: failed: wrong labels.**

## Tried

Replace number reading with one human hint per camera: a frame, a yard line, its yardage and the direction yards increase.

## Measured

- On SEA at AZ play 001 frame 0 the solve was about 154 px off (next spec, 2026-06-23).

## Learned

- A hint fixes the origin, but every line must still be labelled. Diagonal lines, one-yard hash ticks and duplicate lines each shifted the labels.

## In the code today (2026-11-30)

`calib_hints` in `meta.yaml` belongs to this path. The pipeline does not use it.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-22-hinted-field-registration-design.md), [plan](../../Archive/specs-and-plans/2026-06-22-hinted-field-registration.md)
- Commits: 5735737
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
