---
type: concept
kind: stage
status: not built
updated: 2026-12-01
---

# Play data

Layer 1's single output: one versioned folder per play locating every object on every frame, with how each value was obtained. The render and viewer read nothing else.

**Pipeline stage** · status: **not built**

## Today

- Not built. Today a play's results are spread over stage files: `cameras.npz`, `tracks.parquet`, `poses_*.json` (Python pickles), `identity_resolved.pkl`, `ball.json`.
- A [remote run](../Reference/remote-runs.md) keeps these files on the PC, in one folder per code version. They are never published.
- The format is being settled with the owner: [draft design](../Superpowers/specs/2026-12-01-play-data-format-design.md). It replaces the Foundations plan's Layer 1 output section, which breaks five settled choices.

## Where in the code

- Not built yet. Its inputs are written by `scripts/08b_export_play_dir.py`, `05f`, `05p`, `08c` and `08y`.

## Notes

- **Findings:** [Pipeline runs and versions](../Findings/pipeline-and-versions.md)
- **Decisions:** [0002: Layers 1 and 4 first](../Decisions/0002-layers-1-and-4-first.md), [0019: Run plays from the laptop](../Decisions/0019-remote-runs.md)
- **Related:** [Player body](player-body.md), [Ball](ball.md), [Play events](play-events.md), [Render and viewer](render-and-viewer.md)

## Next

Write the format down, export play 1 into it, and make Layer 4 read only it. See the [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz).
