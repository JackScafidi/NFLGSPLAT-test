---
type: findings
date: 2026-07-17
subject: calibration-attempts
outcome: "fixed the bug, not the problem"
---

# The missing 90-degree roll in the cross-camera start

**Outcome: fixed the bug, not the problem.**

## Tried

Give the hypothesised endzone camera the 90-degree roll that the rotated view implies.

## Measured

- With the roll: 405 inliers within 15 px (20 px median) at C = (-115, 0, 25), from none before.
- Real acceptance still failed, at 87 px median under the true camera; `solve_fixed_center` kept 0 frames (memory note, archived below). Its branch was left unmerged as superseded.

## Learned

- The limit was the matches, not the search.

## In the code today (2026-11-30)

Superseded by the jersey-identity attempt.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-17-cross-camera-bootstrap-roll-fix-design.md), [plan](../../Archive/specs-and-plans/2026-07-17-cross-camera-bootstrap-roll-fix.md)
- Commits: 4392390 (spec only)
- [Memory note: endzone-camera-bringup](../../Archive/agent-context/endzone-camera-bringup.md)
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
