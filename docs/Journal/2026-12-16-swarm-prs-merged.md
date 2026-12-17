---
type: journal
date: 2026-12-16
---

# The swarm PRs merged

## What was done

- The last nine PRs with a single review and four reported defects were checked by Sonnet
  agents and Opus: all approved, all four defects real and fixed on their branches.
- The swarm PRs merged in the owner's order, in five integration PRs (#87 to #91):
  [the finding](../Findings/pipeline-and-versions/2026-12-16-swarm-prs-merged.md).
  [0030](../Decisions/0030-one-source-for-game-facts.md) is accepted; `meta.yaml` gains `offence:`.

## What was measured

Nothing on footage. CPU suite at the last merge: 2,899 passed, 38 skipped, 0 failed.

## What it means

`main` holds the reviewed code play 1 will first run on here.

## Next

- Fill in `offence:` in play 1's `meta.yaml` ([checklist](../Reference/play-1-inputs.md)), then stage 8.
- On play 1: the checks that gate #29 and #63, and re-measure appearance pairing.
- Follow-ups in the finding: lens support where the render still refuses a lens.

## Related

- **Concepts:** [Cameras](../Concepts/cameras.md), [Identity](../Concepts/identity.md), [Play data](../Concepts/play-data.md)
