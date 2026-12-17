---
type: findings
date: 2026-12-15
subject: tooling
---

# A Claude review workflow of 16 agents does not fit a Pro plan

A whole-codebase review with 15 finder agents and a critic spent 2,582,067 subagent tokens and 411
tool calls in 588 s and returned nothing: the weekly limit stopped all 16.

## Tried

An Opus workflow over the codebase on 2026-12-15, on the owner's Pro plan. The figures are as the
session that ran it reported them.

## Measured

2,582,067 subagent tokens, 411 tool calls, 588 s, no result.

The review was then done by Gemini reading each area and Claude checking the cited lines
([what it found](../pipeline-and-versions/2026-12-16-wider-review-and-fixes.md)).

## Learned

Give the bulk reading to Gemini. Don't start Claude workflows on this plan.

## In the code today

Nothing.

## Related

- [The subject](../tooling.md) · **Concepts:** none directly.
