---
type: findings
date: 2026-12-15
subject: tooling
---

# Gemini cannot run commands headless; a loop that runs the checks for it works

`agy` 1.5.31 soft-denied every shell command in headless mode, whatever was allowed. A loop where
Claude runs the checks and sends failures back passed on its second round, in about 45 s.

## Tried

Allow rules passed with `--settings`, in the global `settings.json` and in the shared `config.json`;
a `PreToolUse` hook returning allow; `always-proceed` paired with a hook that denies.

## Measured

- Every allow rule was soft-denied ("no grants for project CLI Project").
- The hook was never called before the soft-deny.
- Claude Code's safety check refused `always-proceed` plus the deny hook.
- `gemini_loop.py`, medium model: round 1 failed both checks, round 2 passed, exit 0, about 45 s.
- `agy --mode plan` answers read-only questions headless. It cannot list folders, so name the files.
  For a long review it may stop to ask for plan approval: say in the task that nobody can approve.

## Learned

Don't retry an auto-approver. Use the loop to write and plan mode to read.

## In the code today

Nothing in this repo: the loop is part of the owner's `gemini` skill.

## Related

- [The subject](../tooling.md) · **Concepts:** none directly.
- **Decisions:** [0032](../../Decisions/0032-who-writes-and-who-reviews-code.md)
