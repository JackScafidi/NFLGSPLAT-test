---
type: findings
date: 2026-07-22
subject: calibration-attempts
outcome: "correct pairs, far too few"
---

# Endzone camera from jersey identity

**Outcome: correct pairs, far too few.**

## Tried

Name players separately in each camera by jersey and team, then join on the name, with no geometry.

## Measured

- Synthetic, several plays: centre within 0.062 m, 75 of 75 frames.
- Real (play 002): 5 players shared across cameras, and 0 of 327 frames reached the 4 matches a frame needs (median 1). More plays add frames that carry about 1 each.

## Learned

- Identity gives correct correspondence but is sparse, so it cannot carry a per-frame camera solve.
- Bounding the camera to its known end excludes the mirror.

## In the code today (2026-11-30)

`identity_precompute.py` is used by `scripts/08c_identity_all22.py`, so the identity half lives on. `endzone_multiplay.py` is reached from `02_autocalibrate.py`.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-22-jersey-identity-endzone-calibration-design.md), [plan](../../Archive/specs-and-plans/2026-07-22-jersey-identity-endzone-calibration.md)
- Commits: 64f67fd
- [Memory note: endzone-camera-bringup](../../Archive/agent-context/endzone-camera-bringup.md)
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
