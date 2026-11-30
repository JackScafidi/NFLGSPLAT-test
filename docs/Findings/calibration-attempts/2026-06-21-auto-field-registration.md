---
type: findings
date: 2026-06-21
subject: calibration-attempts
outcome: "failed: numbers unreadable"
---

# Automatic registration: classical detection and number reading

**Outcome: failed: numbers unreadable.**

## Tried

Find yard lines and hash marks with classical vision, read the painted numbers with OCR, and solve a camera on every frame.

## Measured

- The painted-number OCR found nothing on real footage: full frame and band-cropped, at both rotations, all empty (next spec, 2026-06-22).

## Learned

- Number reading was the only source of absolute yardage, so without it nothing registers.
- Line and hash detection, the per-frame solve and the camera file format were sound and were kept.

## In the code today (2026-11-30)

`run_autocalib.py` and `register_frame.py` are reached only from `scripts/02_autocalibrate.py`, which the pipeline does not call.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-21-auto-field-registration-design.md), [plan](../../Archive/specs-and-plans/2026-06-21-auto-field-registration.md)
- Commits: ee3975e
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
