---
type: decision
status: accepted
date: 2026-12-11
---

# 0029: A lookup in CLAUDE.md, and a shorter STATE.md

## Context

The owner asked for the vault to work as a wiki, to use fewer tokens. Most of it
already did ([0020](0020-context-budget.md), [0021](0021-bite-sized-findings.md)):
every folder has an index with one line per note, the largest live note is about
3,800 words, and `tests/test_docs_vault.py` fails when a note is left out of its
index. Two costs were left:

- `CLAUDE.md` said to start at `STATE.md` or "a folder's index" without saying
  which, so a session would open `STATE.md` (1,276 words) first for any question.
- 665 of those 1,276 words (52 %) were the open items of 2026-09-10, which the
  note itself called out of date. The text was nowhere else.

## Decision

Chosen by the owner on 2026-12-11, after being told the gain would be small:

- `CLAUDE.md` names the index for each kind of question: state and next,
  `STATE.md`; tried yet, `Findings/Findings.md`; why, `Decisions/Decisions.md`;
  how to, `Home.md`; a play, `Plays/Plays.md`. It stays within 350 words.
- The 2026-09-10 open items move word for word to a finding,
  [Open items on 10 September](../Findings/pipeline-and-versions/2026-09-10-open-items-on-10-september.md),
  linked from `STATE.md`. `STATE.md` goes from 1,276 to about 630 words.

Considered: a one-line catalog of all 288 live notes (about 6,000 tokens, more
than the two indexes it would replace) and a `summary:` field on every finding
(the index titles already say the result).

## Consequences

- A session reads about 650 fewer words when it opens `STATE.md`, and skips it
  when the question is not about the state. The tokens saved per session are
  not measured.
- The old open items stay searchable, since they are not in `Archive/`.
- More per-session cost is outside the vault, in plugin skill descriptions and
  the superpowers start hook; this decision does not touch them.

## Related

- **Concepts:** none directly (how notes are kept).
- **Decisions:** [0020: A short CLAUDE.md](0020-context-budget.md),
  [0021: Small findings](0021-bite-sized-findings.md)
