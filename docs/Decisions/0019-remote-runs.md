---
type: decision
status: accepted
date: 2026-11-29
---

# 0019: Run plays from the laptop, on the PC

## Context

The owner works on a laptop and wants all processing on this PC, which is
switched on through a smart plug. The clips and body data are on the laptop
first. This repository is public and a fork, and NFL footage must never go on
GitHub. Design:
[Remote runs](../Superpowers/specs/2026-11-29-remote-runs-design.md).

## Decision

Chosen by the owner on 2026-11-29:

- The laptop sends a snapshot of its code, uncommitted edits included, and
  every input to the PC over Tailscale and SSH. Nothing in a job depends on the
  laptop once it has started.
- Each run makes two renders. The one on the drawn field, the whole-play
  measures and a status page go on `results/` branches of this repository. The
  one on the footage field stays on the PC, with all footage and play data.
- The plug is worked by hand in the Alexa app.

## Consequences

- The publish list is three files. Anything else is refused.
- Changed code or inputs always get a new run folder. `--fresh` and single-stage
  redo are not used, because `--fresh` keeps old render frames and some stages
  rewrite their own inputs.
- No result counts until a job has survived the laptop disconnecting.
- `main` needs a ruleset before the PC gets its publishing key.
- Each run costs one more render.
- The owner judged that publishing the drawn-field render fits the NFL+ and
  SMPL-X licences.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Render and viewer](../Concepts/render-and-viewer.md)
- **Decisions:** [0014: One settings layer for this machine's paths and interpreters](0014-machine-settings-layer.md), [0017: Archive the SLURM path](0017-archive-the-slurm-path.md)
- **Plan:** [Remote runs](../Superpowers/plans/2026-11-29-remote-runs.md)
