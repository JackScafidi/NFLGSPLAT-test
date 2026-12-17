---
type: decision
status: accepted
date: 2026-12-15
---

# 0032: Gemini writes base code, Sonnet codes, Opus reviews

## Context

The owner wants Claude usage to last longer and has a Gemini plan. The earlier rule was "Gemini
writes, Claude reviews".

## Decision

Chosen by the owner on 2026-12-15: Gemini writes the base code (new modules, tests, boilerplate),
Sonnet agents do further coding (wiring, call-site changes), and Opus reviews.

## Consequences

- Every changed line is reviewed, and tests and lint run, before a commit. Small review fixes stay
  with the reviewer.
- What Gemini cannot do is in [the finding](../Findings/tooling/2026-12-15-gemini-cannot-run-commands-headless.md).

## Related

- **Concepts:** none directly (how the work is done).
