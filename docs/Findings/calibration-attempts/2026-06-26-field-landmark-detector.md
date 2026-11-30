---
type: findings
date: 2026-06-26
subject: calibration-attempts
outcome: "built, never trained on real labels that shipped"
---

# A learned field-landmark detector

**Outcome: built, never trained on real labels that shipped.**

## Tried

Train a small network to find named field landmarks, including painted numbers for spread across the field.

## Measured

- 225 tests passed at merge. The spec of 2026-07-04 replaced it before the 100 to 150 hand-labelled frames per clip were made.
- No trained result is recorded.

## Learned

- Two risks if it is ever trained: landmark classes never labelled in a frame get no training signal and can fire confidently when absent; and the yard window must match when labelling, training and running (memory note, archived below).
- Only colour and blur augmentation shipped; geometric augmentation was left for later.

## In the code today (2026-11-30)

`nfl_gsplat/landmarks/` remains. The pipeline does not call it.

## Full record

- [Spec](../../Archive/specs-and-plans/2026-06-26-field-landmark-detector-design.md), [plan](../../Archive/specs-and-plans/2026-06-26-field-landmark-detector.md)
- Commits: 026c6a2
- [Memory note: landmark-detector-bringup-risks](../../Archive/agent-context/landmark-detector-bringup-risks.md)
- [All attempts](../calibration-attempts.md) · **Concepts:** [Cameras](../../Concepts/cameras.md)
