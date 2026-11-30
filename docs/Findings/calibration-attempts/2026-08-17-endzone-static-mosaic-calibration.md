---
type: findings
date: 2026-08-17
subject: calibration-attempts
outcome: "worked in part; its pieces live on"
---

# Endzone camera from paint gathered over the whole clip

**Outcome: worked in part; its pieces live on.**

## Tried

The endzone camera only turns, so frames relate by exact homographies. Register every frame to one, gather the paint there, label it from two human anchors, and solve one camera.

## Measured

- Frame-to-frame registration 0.2 to 0.6 px, against 87 px from players.
- First real run (2026-08-18): line ends are the image edge, not the sidelines, so the hash rows supply the cross-field scale. Dense propagation then gave 1004 of 1302 frames with a camera, from 88.
- Verified frames rose from 104 to 473 at refine stride 1. The unverified back half (853 to 1301) has bad cameras, not missing paint: only 13 % look inside the labelled span.
- The reference solve stopped passing its own gates on OpenCV 5 and NumPy 2.4; `--reuse-reference` takes the solved one.

## Learned

- Yard lines alone leave part of the homography unobservable; hash rows fix it.
- Labelling by rank fails when players hide a line; anchors must span the outermost lines.
- A bug in the shared focal solve (an absolute threshold) had cost 5772 px of median focal error for cameras on a field axis; now 0.345 px.

## In the code today (2026-11-30)

`endzone_mosaic.py` is imported by `scripts/08h_endzone_track.py`, which the pipeline runs. The endzone camera itself is now solved on its paint by `scripts/08l`.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-08-17-endzone-static-mosaic-calibration-design.md), [plan](../../Archive/specs-and-plans/2026-08-17-endzone-static-mosaic-calibration.md)
- Commits: dc43178, 1cfca1c
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
