---
type: decision
status: accepted
date: 2026-11-30
---

# 0021: Small findings, refiled by subject, with nothing lost

## Context

The nine findings files held 106,441 words; one entry alone held 24,586. Reading
for one result meant reading thousands of words about others. The owner wants the notes
organised before play 1 runs on this PC, with no loss: trial and error matters as much
as results.

## Decision

Chosen by the owner on 2026-11-30:

- Split, not summarised. Each finding is a small dated note in its subject's folder,
  word for word. Pieces filed under the wrong subject moved to the right one, and
  "Motion and smoothness" is a new subject.
- The untouched originals stay in `Archive/findings-2026-09/`.
- A note that a later one withdraws opens with what was withdrawn and where.
- Each subject lists what was tried and did not work.
- The 15 finished specs and plans are archived, each with a finding on what was tried,
  measured, learned and kept. Claude's old memory notes likewise, and `Agent-context/`
  is gone.

## Consequences

- Checked against Git: 106,441 words before and after, the same words. No other note was
  deleted.
- `tests/test_docs_vault.py` fails if any line of the originals is missing from the
  notes, or a note grows past 1,600 words.
- Measured: no paragraph of the findings was repeated, so none was cut. The 2,000-word
  date table in `Findings.md`, which repeated every heading, is replaced by the indexes.
- The archive holds the text a second time, so searches should skip it.
- Retractions were found by searching for words such as "retraction", "withdrawn" and
  "invalid". A correction worded otherwise may not be linked.
- [0018](0018-capitalize-vault-folders.md) names `Agent-context`, which is now archived.

## Related

- **Concepts:** [Plausibility rulers](../Concepts/plausibility-rulers.md), [Cameras](../Concepts/cameras.md)
- **Decisions:** [0004: `docs/` is an Obsidian vault that extends the existing folders](0004-docs-vault-structure.md), [0020: A short CLAUDE.md](0020-context-budget.md)
