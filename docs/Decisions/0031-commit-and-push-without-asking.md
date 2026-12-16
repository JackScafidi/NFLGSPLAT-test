---
type: decision
status: accepted
date: 2026-12-15
---

# 0031: Commit and push without asking; still a branch and a PR

## Context

The root `CLAUDE.md` says "Commit or push only when the owner asks". Waiting for that yes slows the
work and costs Claude usage.

## Decision

The owner gave standing permission on 2026-12-15 to commit and push finished, checked work without
asking. Work still goes on a branch with a pull request. No merging and no force-push unless asked.

## Consequences

- This overrides the `CLAUDE.md` line. That line, and the test that holds it
  (`tests/test_docs_vault.py`), have not been changed yet.
- The other hard rules (no footage, no secrets) stand.

## Related

- **Concepts:** none directly (how the work is done).
