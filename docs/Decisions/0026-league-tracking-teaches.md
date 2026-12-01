---
type: decision
status: accepted
date: 2026-11-30
---

# 0026: League tracking teaches and judges, and never feeds a result

## Context

Public league tracking exists for 2022 weeks 1 to 9, for plays the owner can watch on NFL+
([NFL tracking data](../Reference/nfl-tracking-data.md)). Play 1 (2024) has none. The owner
asked whether it could train models that then work on games without it.

## Decision

Chosen by the owner on 2026-11-30:

- **Play 1 first, then one 2022 truth play.** Play 1 shows this PC reproduces v122; the truth
  play shows whether positions, the ball and event times are right. Rejected: play 1 only
  (no truth); a 2022 play instead (no known baseline).
- **Tracking may teach during the build.** The finished pipeline never uses it.

| Teaches | How well |
| --- | --- |
| Officials: a person on the field with no tracked man near | Well, nearly free |
| How men move, by position and kind of motion | Best; needs no film |
| Who is who, men in piles, event times | Well |
| The ball | Partly: no height |
| The 17 joints | Not at all: 10 cm is 8 px sideline, one film frame at 8 m/s another 10. They stay with the owner's marks ([0024](0024-football-keypoint-model.md)) |

Agreed: the first round is motion and officials only, the rest if the truth play works.

## Safeguards

- Cameras never come from the tracking, or a camera error would hide itself.
- Games are split before any use: teach or test, never both. The four held-back games of
  0024 stay out of both.
- A label is used only where it agrees with the film; disagreements are kept and counted.
- The final proof is a game with no tracking, judged by the owner's marks.
- Licence CC BY-NC 4.0: the data is never published, and models trained on it are treated as
  non-commercial and unpublished until the rules are checked.

## Consequences

- Every teaching play needs its cameras solved and its tracking aligned first. An alignment
  error repeats in every label.

## Related

- **Concepts:** [Referees](../Concepts/referees.md), [Identity](../Concepts/identity.md), [Placement](../Concepts/placement.md), [Ball](../Concepts/ball.md), [Play events](../Concepts/play-events.md)
- **Decisions:** [0023](0023-data-foundations.md), [0025](0025-motion-choices.md)
