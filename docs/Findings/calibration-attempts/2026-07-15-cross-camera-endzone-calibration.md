---
type: findings
date: 2026-07-15
subject: calibration-attempts
outcome: "failed on real footage"
---

# Endzone camera from players seen by both cameras

**Outcome: failed on real footage.**

## Tried

The sideline camera places each player's feet on the field; match those points to feet in the endzone view.

## Measured

- Synthetic: centre within 0.06 m, focal within 2 %.
- Real: even the true endzone camera reprojects the matches at 87 px median, and only about 198 of 5600 are tight. The mirrored camera scored more (366) than the true one.

## Learned

- The sideline's weak axis is the one the endzone measures best, and about 85 % of geometric matches are the wrong man.
- Measured again on 2026-08-27 with better cameras: 4.5 m median per frame, 3.31 m by trajectory. Median disagreement (1.06 m along, 1.29 m across) is as large as the gap between players, so no matching recovers it. Identity can give correspondence; correspondence cannot give identity.
- A synthetic test passed because both sides shared the same mistake (no roll).

## In the code today (2026-11-30)

`cross_cam_calib.py` is reached only from `run_autocalib.py`. Today's pairing uses rays and film, not this.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-15-cross-camera-endzone-calibration-design.md), [plan](../../Archive/specs-and-plans/2026-07-15-cross-camera-endzone-calibration.md)
- Commits: 07637c3
- [Memory note: endzone-camera-bringup](../../Archive/agent-context/endzone-camera-bringup.md)
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
