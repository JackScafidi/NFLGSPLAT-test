---
type: decision
status: accepted
date: 2026-12-15
---

# 0030: One source for a play's game facts

## Context

Play 1's game was written into the code: `KC` in the coloured kit and `BAL` in
white in `08t`, `08u`, `08w`, `08c`'s `--teams` and the census ruler, `RED=KC`
and `WHITE=BAL` as pipeline defaults, and `--week 1` five times in
`pipeline_play.sh`. A play from another game would run without an error and get
play 1's teams and roster week. The same facts also sat in three places that
disagreed on form: `meta.yaml` (`nfl_gsplat/utils/meta.py`, used only by the
older stages), the remote play files (`configs/plays/*.yaml`) and environment
variables. The owner asked on 2026-12-15 for one common organization that later
work builds on.

## Decision

Proposed by Claude in the [codebase review](../Findings/pipeline-and-versions/2026-12-15-codebase-review-before-play-1-runs-here.md),
under the owner's instruction of 2026-12-15 to work on its own; the owner
accepts it by merging the PR.

- The play-dir's `meta.yaml` holds the game facts: season, week, home and away
  teams, `coloured_kit` (the team in the coloured kit) and fps.
  `nfl_gsplat.utils.meta` reads and checks it (`load_play_meta`, `kit_team`,
  `white_kit`, `--shell`).
- `pipeline_play.sh` resolves the facts once, from `meta.yaml` or from `RED`,
  `WHITE` and `WEEK` (the remote play file's options), and passes them to every
  stage as flags. It stops when any is missing.
- No stage defaults to a team or a week.

## Consequences

- Play 1 runs as before once its `meta.yaml` exists
  ([checklist](../Reference/play-1-inputs.md)); the same values reach the same code.
- A new game needs its `meta.yaml` (`scripts/new_play.py --coloured-kit`) or the
  three options; forgetting them stops the run instead of mislabelling teams.
- Still play-1-specific, for later: kit and helmet colours (`render/uniform.py`,
  `render/helmet.py`, `05k`, `05d`), the frame rate (59.94 written in eight files),
  and the rule that one team wears white.
- The [pipeline runner](../Journal/2026-11-25-pipeline-runner-core.md) should take
  its per-play settings from the same file when the stages move to it.

## Related

- **Concepts:** [Identity](../Concepts/identity.md), [Census](../Concepts/census.md), [Play data](../Concepts/play-data.md)
- **Decisions:** [0014: Machine settings layer](0014-machine-settings-layer.md), [0019: Remote runs](0019-remote-runs.md)
