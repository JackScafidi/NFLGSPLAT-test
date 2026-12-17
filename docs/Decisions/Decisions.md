---
type: index
updated: 2026-12-11
---

# Decisions

One note per decision, numbered in order. A decision is never edited to say
something else: a later decision supersedes it, and both say so in `status`.
New note: copy [the template](../Templates/decision.md).

| # | Decision | Status | Date |
| --- | --- | --- | --- |
| [0001](0001-local-only-no-pace.md) | Run everything locally; no PACE, no SLURM | accepted | 2026-11-24 |
| [0002](0002-layers-1-and-4-first.md) | Build Layer 1 (extraction) and Layer 4 (viewing) first | accepted | 2026-11-24 |
| [0003](0003-ignore-e501.md) | Ignore ruff's line-length rule (E501) | accepted | 2026-11-24 |
| [0004](0004-docs-vault-structure.md) | `docs/` is an Obsidian vault that extends the existing folders | accepted | 2026-11-24 |
| [0005](0005-dont-merge-twin-tracks-by-box-geometry.md) | Don't merge twin tracks by box geometry | accepted | 2026-09-10 |
| [0006](0006-regressor-pose-is-not-a-pairing-cue.md) | Don't pair cameras by the regressor's body pose | accepted | 2026-09-08 |
| [0007](0007-box-bottom-is-the-one-view-ground-point.md) | Keep the box bottom as the one-view ground point | accepted | 2026-09-08 |
| [0008](0008-officials-not-by-shirt-stripes.md) | Don't find officials by shirt stripes alone | accepted | 2026-09 |
| [0009](0009-no-per-frame-camera-refine-to-yard-lines-alone.md) | Don't refine per-frame cameras to the yard lines alone | accepted | 2026-09 |
| [0010](0010-endzone-camera-not-refined-to-its-paint.md) | Don't refine the endzone camera to its own paint | accepted | 2026-09-05 |
| [0011](0011-endzone-pitch-not-from-ankle-ruler.md) | Don't set the endzone pitch from the ankle ruler alone | accepted | 2026-09-05 |
| [0012](0012-no-seeding-joint-solve-from-another-play.md) | Don't seed the joint solve with another play's mount | accepted | 2026-09-05 |
| [0013](0013-bound-implied-lens-in-paint-labelling.md) | Bound the paint reader's implied lens to the seed play's | accepted | 2026-09-05 |
| [0014](0014-machine-settings-layer.md) | One settings layer for this machine's paths and interpreters | accepted | 2026-11-25 |
| [0015](0015-camera-above-the-field.md) | The joint solve keeps the camera above the field | accepted | 2026-11-24 |
| [0016](0016-one-numpy-2-environment.md) | One NumPy 2 environment for the whole pipeline | proposed (direction chosen) | 2026-11-25 |
| [0017](0017-archive-the-slurm-path.md) | Archive the SLURM path, don't delete it | accepted | 2026-11-25 |
| [0018](0018-capitalize-vault-folders.md) | Capitalize the vault's top-level folders | accepted | 2026-11-25 |
| [0019](0019-remote-runs.md) | Run plays from the laptop, on the PC | accepted | 2026-11-29 |
| [0020](0020-context-budget.md) | A short CLAUDE.md, and rules for when to write notes | accepted | 2026-11-30 |
| [0021](0021-bite-sized-findings.md) | Small findings, refiled by subject, with nothing lost | accepted | 2026-11-30 |
| [0022](0022-camera-data-decides.md) | The camera data decides; rules only weigh in | accepted | 2026-11-30 |
| [0023](0023-data-foundations.md) | Data foundations, settled before real footage | accepted | 2026-11-30 |
| [0024](0024-football-keypoint-model.md) | A YOLO model trained on football, with our own 17 points | accepted | 2026-11-30 |
| [0025](0025-motion-choices.md) | Motion choices: the weighing step, set men, feet and the view | accepted | 2026-11-30 |
| [0026](0026-league-tracking-teaches.md) | League tracking teaches and judges, and never feeds a result | accepted | 2026-11-30 |
| [0027](0027-play-data-choices.md) | Play data choices: unseen men, names, events, the ball and arms | accepted | 2026-11-30 |
| [0028](0028-play-data-format-questions.md) | Play data format: what Measured means, the error number, gaze | accepted | 2026-12-02 |
| [0029](0029-wiki-lookup.md) | A lookup in CLAUDE.md, and a shorter STATE.md | accepted | 2026-12-11 |
| [0030](0030-one-source-for-game-facts.md) | One source for a play's game facts (`meta.yaml`), no team or week defaults | accepted | 2026-12-15 |
| [0031](0031-commit-and-push-without-asking.md) | Commit and push without asking; still a branch and a PR | accepted | 2026-12-15 |
| [0032](0032-who-writes-and-who-reviews-code.md) | Gemini writes base code, Sonnet codes, Opus reviews | accepted | 2026-12-15 |
| [0033](0033-long-runs-across-usage-limits.md) | Long unattended work runs across both usage limits | accepted | 2026-12-16 |

Decisions 0005 to 0013 come from HANDOFF.md's "What has been measured and
rejected" list (recorded 2026-11-24, evidence word for word). Many more
rejections are recorded inside the [findings](../Findings/Findings.md) entries;
search them for "rejected" or "not shipped".

## Older dead ends (memory note not in the repo)

HANDOFF.md ended its rejected list with this summary of a memory note,
`measured-dead-ends.md`, that was never committed:

> Memory `measured-dead-ends.md` has the numbers. Headlines: endzone from paint
> (dead); per-detection team labels and looser gates in the linker (worse);
> generic and football-trained re-ID embeddings (neutral / worse than ImageNet
> at the linker's question); a whole-field coverage gate (rejected the right
> camera); numerals as the only ruler (constant was wrong — the hashes caught it).

"Endzone from paint (dead)" was later overturned: `scripts/08l` now solves the
endzone camera on its paint (see [the pipeline](../Reference/pipeline.md)).
