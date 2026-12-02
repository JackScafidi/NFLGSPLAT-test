---
type: concept
kind: stage
status: format built, not yet written by the pipeline
updated: 2026-12-02
---

# Play data

Layer 1's single output: one versioned folder per play locating every object on every frame, with how each value was obtained. The render and viewer read nothing else.

**Pipeline stage** · status: **format built (stage 1); the pipeline does not write it yet**

## Today

- The format is built and tested on made-up data (stage 1, 2026-12-02): per joint and frame, the position, an error with direction, which cameras read it and how far apart they were, shares and moves, and the head headings read from the film ([0028](../Decisions/0028-play-data-format-questions.md)). Labels are worked out on read. [How to use it](../Reference/play-data-format.md); [design](../Superpowers/specs/2026-12-02-play-data-format-design.md).
- Nothing in the pipeline writes it yet. A play's results are still spread over stage files: `cameras.npz`, `tracks.parquet`, `poses_*.json` (Python pickles), `identity_resolved.pkl`, `ball.json`.
- Today's viewer export (`05k --export-joints`) converts into it, with every row Unknown: it records no cameras or errors.
- A [remote run](../Reference/remote-runs.md) keeps these files on the PC, in one folder per code version. They are never published.

## Where in the code

- `nfl_gsplat/play_data/`: the format, its checks, `labels()` and `from_viewer_json()`. Tests: `tests/test_play_data.py`.
- The inputs a full export will draw on are written by `scripts/08b_export_play_dir.py`, `05f`, `05p`, `08c` and `08y`.

## Notes

- **Findings:** [Pipeline runs and versions](../Findings/pipeline-and-versions.md)
- **Decisions:** [0002: Layers 1 and 4 first](../Decisions/0002-layers-1-and-4-first.md), [0019: Run plays from the laptop](../Decisions/0019-remote-runs.md)
- **Related:** [Player body](player-body.md), [Ball](ball.md), [Play events](play-events.md), [Render and viewer](render-and-viewer.md)

## Next

Stage 2 records what each step moves; stage 8 converts play 1's real export; later stages fill the errors, shares and names. Then Layer 4 reads only this. See the [build stages](../Superpowers/plans/2026-11-30-foundations-build-stages.md).
