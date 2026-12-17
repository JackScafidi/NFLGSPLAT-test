---
type: journal
date: 2026-12-15
---

# Codebase review before play 1 runs here

## What was done

- A review of the whole codebase before play 1's first run on this PC, with a look at
  published sports work: [the finding](../Findings/pipeline-and-versions/2026-12-15-codebase-review-before-play-1-runs-here.md).
- Five fixes on `review/play-meta-and-pipeline-guards`: the play's game facts come from one
  `meta.yaml` ([0030](../Decisions/0030-one-source-for-game-facts.md), proposed), no silent
  reconstruction fallback in the export stage, crashes no longer pass the teams stage.
  Gemini wrote the base module, a Sonnet agent wired it in, Claude (Opus) reviewed.

## What was measured

Nothing on footage. CPU suite on the branch: 2316 passed, 20 skipped (`946e538`); `main` had
one failure of its own (`test_settings`).

## After the usage limit (2026-12-16)

The wiring was reviewed and the PR opened (JackScafidi/NFLGSPLAT-test#31). A Gemini-led review of
all 14 areas followed; its confirmed defects are fixed on the same branch
([the finding](../Findings/pipeline-and-versions/2026-12-16-wider-review-and-fixes.md)). The
swarm's 66 open PRs were checked again ([verdicts](../Findings/pipeline-and-versions/2026-12-16-second-look-at-the-swarm-pr-review.md)).

## Next

- Merge the open PRs in the verdicts' order, this one last (the owner).
- Write play 1's `meta.yaml` ([checklist](../Reference/play-1-inputs.md)), then stage 8.
- On play 1, re-measure appearance pairing: its smoothing changed.

## Related

- **Concepts:** [Identity](../Concepts/identity.md), [Play data](../Concepts/play-data.md)
