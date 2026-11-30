---
type: findings
date: 2026-07-06
subject: calibration-attempts
outcome: "worked: first full-play camera"
---

# One fixed camera centre for the whole play

**Outcome: worked: first full-play camera.**

## Tried

The camera is on a tripod, so solve one shared centre with a rotation and focal length per frame, over all frames at once.

## Measured

- SEA at AZ play 001, sideline: 816 of 986 frames within 6 px (median 1.39 px), centre (-3.6, 80.5, 35.9) m, focals 5954 to 8323 px following the zoom.
- The static-graphics filter took good frames from 375 to 816 of 986.

## Learned

- Per-frame solving of a flat field through a long lens is multimodal. Do not trust it even as a starting point.
- Left and right hash labels depend on which side the camera is. A mirrored labelling keeps every homography perfect and fits no rigid camera.
- Broadcast graphics corrupt hash rows; a census of static 16 px cells removes them.
- Order matters: resolve the mirror, then solve on clean frames only, then rescue the rest with the centre fixed.

## In the code today (2026-11-30)

`joint_solve.py` is imported by `from_paint.py` and `from_helmets.py`. The fixed-centre idea carries through to today's cameras.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-06-fixed-center-joint-solve-design.md), [plan](../../Archive/specs-and-plans/2026-07-06-fixed-center-joint-solve.md)
- Commits: fc85104
- [Memory note: next-cycle-focal-pose-from-homography](../../Archive/agent-context/next-cycle-focal-pose-from-homography.md)
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
