---
type: decision
status: accepted
date: 2026-12-16
---

# 0033: Long unattended work runs across both usage limits

## Context

The owner's Claude and Gemini plans each have a usage window, and long work outlasts both.

## Decision

Chosen by the owner on 2026-12-16: when Gemini's quota runs out, wait for its reset and do the work
with Claude meanwhile. When Claude's runs out, wait and repeat. If Claude's window resets before
Gemini's, use at most half of the 5-hour window, keeping the rest for when Gemini returns. Run
without asking.

## Consequences

- Wake-ups are scheduled at the reset times, not polled.
- Claude's use is read from the app, Gemini's from `gemini-quota/quota.json` in the user folder.

## Related

- **Concepts:** none directly (how the work is done).
- **Decisions:** [0032: who writes and who reviews](0032-who-writes-and-who-reviews-code.md)
