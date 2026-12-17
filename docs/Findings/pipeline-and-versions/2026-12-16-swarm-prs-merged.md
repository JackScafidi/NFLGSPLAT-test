---
type: findings
date: 2026-12-16
subject: pipeline-and-versions
---

# The swarm PRs merged, in five integration PRs

65 of the 69 PRs #17 to #86 are in `main`; #50 and #77 are closed as duplicates, and #29 and #63
wait for their play-1 checks. The CPU suite at the last merge: 2,899 passed, 38 skipped, 0 failed.

## Tried

The owner's merge plan (`REVIEW.md`, 2026-12-16), wave by wave, as corrected by
[the second look](2026-12-16-second-look-at-the-swarm-pr-review.md). `main` takes changes only
through a PR with Ruff and both CPU test jobs green, so each wave was merged locally (one merge
commit per PR, conflicts resolved as the plan says) and landed as one integration PR: waves 1-2
(#87), 3 (#88), 4-5 (#89), 6-7 (#90), 8 (#91). Sonnet agents did the merges; Opus reviewed every
resolution. Nothing was run on footage.

Changes from the plan: #29 and #63 held (a correction must measure better first); #31 keeps
`94c66ad` (#63 held) and `1dd93e3` (#33 closed); the follow-up "item 68" became loud refusals,
not lens support (below); #77 and #50 closed as planned.

## Measured

- CPU suite per wave: 2,327, 2,559, 2,847 and 2,899 passed, 0 failures apart from
  `test_remote_gate_all::test_the_command_runs_real_jobs`. That test failed in three full runs
  (locally and once on Windows CI, "not published" inside its 1 s window) and passed alone each time.
- Vault test 429 passed; `bash -n` and ruff clean. The stage-order tests skip on Windows; they
  first ran against the merged `pipeline_play.sh` on Linux CI (#89 onwards), and passed.

## Learned

- An automated fixer pushed "Merge main into <branch>" commits to #18, #25, #26, #51 and #52
  after their content was already in `main`. GitHub then sees the PR as unmerged; those PRs were
  closed with a comment naming the integration PR. A commit message saying "Fix #18" closed #18
  early: write "for #N" in merge-fix commits.
- Still pinhole when a `lens.json` exists, so they refuse loudly instead: 05k with `--shadows` or
  `--field-mode texture`, the gsplat backend, and `warp_frame` with `prefilter=True`. Not
  refused: `appearance._visible`'s occluder z-buffer is pinhole while its vertex pixels use the lens.
- Lens review notes, none affecting default output: 07j and the calibration-time ground rays use
  raw pixels; a lens camera name missing from `cameras.npz` is ignored without a log line; a
  fold-over NaN reaching triangulation gives a raw `LinAlgError`.
- `atomic_write_text` writes LF, so `clip_offset.json` on Windows lost its CRLF line endings.

## In the code today

`main` after #91. Open: #29, #63 (play-1 checks), #12 (a stage-1 discussion, outside the plan).

## Related

- [Pipeline runs and versions](../pipeline-and-versions.md) · **Concepts:** [Cameras](../../Concepts/cameras.md), [Identity](../../Concepts/identity.md), [Render and viewer](../../Concepts/render-and-viewer.md), [Play data](../../Concepts/play-data.md)
