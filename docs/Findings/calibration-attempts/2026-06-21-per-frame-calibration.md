---
type: findings
date: 2026-06-21
subject: calibration-attempts
outcome: "built, not scaled"
---

# Per-frame calibration by tracked keyframes

**Outcome: built, not scaled.**

## Tried

Click landmarks on a few keyframes, solve those cameras, and track the field homography between them in both directions.

## Measured

- Merged 2026-06-21. The next spec, the same day, gives the reason it was passed over: clicking every play does not scale to a season.

## Learned

- All-22 cameras pan, tilt and zoom: one static camera per play is wrong on every other frame.
- Fail loudly on a gap rather than emit a silently wrong camera.

## In the code today (2026-11-30)

`scripts/02_calibrate_cameras.py` and `02b_track_calibration.py` still exist. The pipeline does not call them.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-21-per-frame-calibration-design.md), [plan](../../Archive/specs-and-plans/2026-06-21-per-frame-calibration.md)
- Commits: 0ef4fce
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
