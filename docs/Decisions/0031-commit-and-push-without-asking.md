---
type: decision
status: accepted
date: 2026-12-15
---

# 0031: Commit and push without asking; still a branch and a PR

## Context

The root `CLAUDE.md` said "Commit or push only when the owner asks". Waiting for that yes slows the
work and costs Claude usage.

## Decision

The owner gave standing permission on 2026-12-15 to commit and push finished, checked work without
asking. Work still goes on a branch with a pull request. No merging and no force-push unless asked.

## Consequences

- The `CLAUDE.md` line, and the test that holds it (`tests/test_docs_vault.py`), say this
  since 2026-12-16, on the owner's word.
- The other hard rules (no footage, no secrets) stand.

## Related

- **Concepts:** none directly (how the work is done).
