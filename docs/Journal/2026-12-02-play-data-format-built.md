---
type: journal
date: 2026-12-02
---

# Play data format: built, and its questions settled

## What was done

- Stage 1 of the [build stages](../Superpowers/plans/2026-11-30-foundations-build-stages.md),
  on the branch `stage-1-play-data-format`, not committed: `nfl_gsplat/play_data/` (schema,
  `write()` and `read()`, `labels()`, `error_m()`, `from_viewer_json()`) and
  `tests/test_play_data.py`. Gemini wrote the code from Claude's spec; Claude reviewed it.
  The design is in the [spec](../Superpowers/specs/2026-12-02-play-data-format-design.md),
  and how to read it is in the [reference](../Reference/play-data-format.md).
- Compaction hooks in `.claude/`: before compacting, the summary lists what is not yet in the
  vault; after, Claude writes it down first.

## What was measured

- `tests/test_play_data.py`: 33 passed, on made-up data only.
- CPU suite on Windows: 2264 passed, 20 skipped, in 575 s, before 0028. Ruff passes.

## Settled by the owner

[0028](../Decisions/0028-play-data-format-questions.md): Measured means the gap fits within the
cameras' own errors (the gap is now stored with direction and error); the viewer shows the
worst error and its direction (`error_direction()`); the gaze readings go in a new `headings`
table.

## Next

- The viewer draws the error's direction (later, with the viewer stages).
- Commit when the owner asks. Not tested: a real play's export (stage 8).

## Related

- **Concepts:** [Play data](../Concepts/play-data.md)
- **Decisions:** [0027](../Decisions/0027-play-data-choices.md), [0028](../Decisions/0028-play-data-format-questions.md)
