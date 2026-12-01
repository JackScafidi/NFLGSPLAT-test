---
type: decision
status: accepted
date: 2026-11-30
---

# 0022: The camera data decides; rules only weigh in

## Context

The project reconstructs a play from camera data. It is not a video that looks roughly
like the play. Some steps replace what the cameras read with something plausible: a
made-up running gait above 4.8 m/s, a foot lock from 2.5 to 4.8 m/s, and posed arms for
the carry, throw and catch. A proposed stage would have held set players still.

## Decision

Chosen by the owner on 2026-11-30:

- A confident reading is never replaced by a rule or a model.
- Knowledge of football is one more piece of evidence, weighed against the readings by how
  sure each is. A set man can still move; that he is set helps find error and drift.
- Feet are not locked. They are built from the data.

How it is applied:

- **Measured:** read from a camera.
- **Estimated:** readings combined with evidence, each weighed by its confidence.
- **Inferred:** no camera read it. It is marked, with the reason, and never passes as
  measured.
- **Replaced:** a reading existed and was overridden. Not allowed in the play data or,
  once the stages land, in the reconstruction.

## Consequences

- The running gait, the foot lock and the posed arms leave the data. Their code stays as
  an option.
- Runners' feet will visibly slide until the readings improve. That is honest, and it
  shows where to work.
- It overrides the finding that [the gait stays](../Findings/pipeline-and-versions/2026-09-25-v116-two-placement-fixes-measured-and-the-pause.md),
  which judged how the render looked. Its film evidence still stands: the fitted
  sprinter is crouched where the film shows long strides, so neither set of legs is
  right.
- A filled gap where nobody saw a man is still allowed, if it is marked inferred.

## Related

- **Concepts:** [Feet](../Concepts/feet.md), [Placement](../Concepts/placement.md), [Play data](../Concepts/play-data.md)
- **Plan:** [build stages](../Superpowers/plans/2026-11-30-foundations-build-stages.md)
