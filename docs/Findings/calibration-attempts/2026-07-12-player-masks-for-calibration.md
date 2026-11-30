---
type: findings
date: 2026-07-12
subject: calibration-attempts
outcome: "kept; not enough for the endzone"
---

# Mask the players before finding hash marks

**Outcome: kept; not enough for the endzone.**

## Tried

Remove player boxes from the image before detecting hash marks.

## Measured

- Unmasked, about 220 hash candidates gave two diagonal rows (-16 and -40 degrees) and 194 px errors.
- With rotation and masking both in, endzone labels were still 67 to 210 px off (spec of 2026-07-15).

## Learned

- Players corrupt paint detection: mask them.
- Field markings alone could not name the lines of a single endzone frame, after about nine prototypes.
  Overturned in September: `scripts/08l` solves the endzone camera on its paint, with the sideline camera and
  the players to judge it.

## In the code today (2026-11-30)

`player_masks.py` is used by `scripts/02_autocalibrate.py`. Later stages mask people too.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-07-12-player-masks-for-calibration-design.md), [plan](../../Archive/specs-and-plans/2026-07-12-player-masks-for-calibration.md)
- Commits: 2ddf25b
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
