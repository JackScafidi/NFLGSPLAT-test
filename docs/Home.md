---
type: index
updated: 2026-11-30
---

# NFLGSPLAT

Two synced broadcast clips of a play (sideline + endzone) in; a clean 3D
recreation and the location of every player's body, head, hands and feet, the
ball and the referees out, on every frame.

- **Where things stand:** [STATE.md](STATE.md)
- **What changes next:** the [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz) (Claude doc)
- **How Claude works here:** [CLAUDE.md](../CLAUDE.md)

## Where things go

| Folder | What lives there | Index |
| --- | --- | --- |
| `Concepts/` | The hubs: goal objects, pipeline stages and measures. Every other note links to the concepts it touches | [Concepts](Concepts/Concepts.md) |
| `Findings/` | What was tried and measured, by subject (cameras, tracking, identity, placement, pose, ball, render, rulers, versions) | [Findings](Findings/Findings.md) |
| `Decisions/` | One note per decision: what was chosen, why, what it rules out | [Decisions](Decisions/Decisions.md) |
| `Journal/` | Dated notes on work left unfinished or unproven (one per session until 2026-11-30) | [Journal](Journal/Journal.md) |
| `Plays/` | One note per play: clips, situation, status | [Plays](Plays/Plays.md) |
| `Reference/` | How-tos and facts to look up | [Pipeline](Reference/pipeline.md), [Play 1's inputs](Reference/play-1-inputs.md), [Remote runs](Reference/remote-runs.md), [Machine settings](Reference/machine-settings.md), [Claude plugins](Reference/claude-plugins.md), [Working method](Reference/working-method.md), [The old environment](Reference/environment-2026-09.md) |
| `Superpowers/` | Design specs and their implementation plans (June to August) | [Specs and plans](Superpowers/Specs-and-plans.md) |
| `Agent-context/` | Claude's memory notes, one fact each | [Memory index](Agent-context/MEMORY.md) |
| `Archive/` | Out-of-date notes, kept for search | [Archive](Archive/Archive.md) |
| `Templates/` | Templates for new notes (Obsidian: *Insert template*) | folder |
| `_attachments/` | Images pasted in Obsidian. **Gitignored**, so no NFL frame is committed by accident | n/a |

## The graph

Open it with **Ctrl+G**; on any note, *Open local graph* (Ctrl+P) shows just
its neighbours. Colours: gold = concepts, red = STATE and Home, blue =
findings, green = decisions, orange = plays, purple = journal, grey =
reference, specs and memory. Archive and templates are hidden. A concept with
few links is where work is missing.

## Other reference notes

- [Plausibility rulers](PLAUSIBILITY.md) and the
  [endzone acceptance runbook](ENDZONE_ACCEPTANCE_RUNBOOK.md).
- [First end-to-end results](RESULTS_first_end_to_end.md) and the
  [photometric appearance design](DESIGN_photometric_appearance.md).
- [HANDOFF.md](HANDOFF.md): now a map of where the old 7660-line journal went.

## Rules for notes

They are in [docs/CLAUDE.md](CLAUDE.md), with when to write one.
