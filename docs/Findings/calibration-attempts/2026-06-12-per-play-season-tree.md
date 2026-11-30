---
type: findings
date: 2026-06-12
subject: calibration-attempts
outcome: "built, then replaced"
---

# Per-play season tree (data layout)

**Outcome: built, then replaced.**

## Tried

One folder per play (`data/{season}/week_NN/AWAY_at_HOME/play_NNN/`), each with its own two clips and everything made from them, in place of one continuous video per game with frame windows.

## Measured

- Merged 2026-06-15. No accuracy to measure; it is a layout.

## Learned

- Clips are per play and cameras are per play, because broadcast cameras pan, tilt and zoom every snap. That still holds.
- The season-tree folders themselves were left behind: the working pipeline uses `data/all22/<game>/play_NNN`.

## In the code today (2026-11-30)

The old conda and SLURM runbooks for it are in the Archive.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-12-per-play-season-tree-design.md), [plan](../../Archive/specs-and-plans/2026-06-12-per-play-season-tree.md)
- Commits: 930f096
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
