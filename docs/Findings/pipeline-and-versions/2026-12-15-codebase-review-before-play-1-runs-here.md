---
type: findings
date: 2026-12-15
subject: pipeline-and-versions
---

# Codebase review before play 1 runs here

Seventeen issues found before play 1's first run on this PC. Five that would mislabel a new game or
hide a failure are fixed (PR `review/play-meta-and-pipeline-guards`); twelve are left for later.

## Tried

A review of the whole package (`nfl_gsplat/`, 87,758 lines of Python and shell with tests) on
2026-12-15, before the [stage 8](../../Superpowers/plans/2026-11-30-foundations-build-stages.md)
run of play 1. Read in full: `scripts/pipeline_play.sh`, `nfl_gsplat/utils/meta.py`,
`nfl_gsplat/paths.py`, the settings and runner headers. Searched across all files: machine
paths, swallowed exceptions, hard-coded teams, weeks, frame rates and play-dir file names,
cross-script imports. Compared with published sports work (below). No footage was run: the
inputs are not on this PC yet.

## Measured

Baseline before any change: `ruff check` clean; the CPU suite (`-m "not gpu and not slow and not
real_video"`) is listed in the PR.

**Fixed in the PR**, with tests:

| # | Issue | Where | Risk |
| --- | --- | --- | --- |
| 1 | The export stage silently used `$DIAG/all22_reconstruction.npz` when the play-dir had no `recon.npz` | `pipeline_play.sh` | A new play exports another play's cameras and tracks |
| 2 | The teams stage ended in `\|\| true`, so a crash in `08f` passed as a refusal | `pipeline_play.sh` | A failed stage marked done |
| 3 | Teams and week written in: `KC`/`BAL` in `08t`, `08u`, `08w`, `08c --teams`, the census ruler; `--week 1` five times; `RED=KC`, `WHITE=BAL` defaults | scripts, `render/motion_rulers.py` | Any other game runs with play 1's teams and roster week, without an error |
| 4 | `scaffold_play` wrote `home_team` unquoted, so a home team `NO` read back as a boolean | `season/scaffold.py` | `new_play.py` makes a meta.yaml that fails to load |
| 5 | `08c --home` drew an unknown team in grey | `08c_identity_all22.py` | A silent fallback |

The design for 3 is [decision 0030](../../Decisions/0030-one-source-for-game-facts.md).

**Left open**, most urgent first:

| # | Issue | Evidence | Suggested |
| --- | --- | --- | --- |
| 6 | Resuming after an upstream stage re-runs can mix old and new tables. `endzone` clears the pose and identity markers but not `link`, `split`, `field`, `offset`, `repair`, `twins`, `pair`, `switches`, `roles`, `refit_mono`, `teams` or `play_end`; `--from-paint` without `--fresh` clears only `export` to `endzone` | `pipeline_play.sh` | Use `--fresh` whenever an early stage re-runs, until the stages move to `nfl_gsplat/pipeline/runner.py`, which re-runs by fingerprint |
| 7 | Nothing tests `pipeline_play.sh`; its only check is a real run | `tests/` | Same port; meanwhile `bash -n` in CI |
| 8 | Each stage's output is filtered through `grep`, and the rest is discarded, so a failure may show one line | `pipeline_play.sh` | `tee` each stage to `$P/logs/<stage>.log`, as the runner does |
| 9 | Frame rate 59.94 written in eight files; `meta.yaml` and `new_play.py` default to 30 | `motion_rulers.py`, `05p`, `05s`, `08e`, `08y`, `05d`, `play_timeline.py` | Read it from the clip or `meta.yaml` |
| 10 | Two play-dir layouts: `PlayDir` (`data/{season}/week_NN/...`) and the live one (`data/all22/<game>/play_NNN`). `paths.py` calls itself the one source of paths, but the live stages spell file names out (`tracks.parquet` in 53 files, `cameras.npz` in 53) | `paths.py`, scripts | One `PlayDir` for the live layout, used by every stage |
| 11 | Logic lives in scripts: 29 scripts patch `sys.path`; `05r` loads `05p` and `05o` loads `05n` by file path | `scripts/` | Move shared functions into the package |
| 12 | Two config systems: `configs/pipeline.yaml` through OmegaConf for the older stages, `settings.py` and environment variables for the live ones | `config.py`, `settings.py` | Retire the older one with the older stages |
| 13 | Kit and helmet colours per team in six dicts | `render/uniform.py`, `render/helmet.py`, `05k`, `05d`, `05q`, `08c` | One team-colour table |
| 14 | The kit rule assumes one team in white | `tracking/kits.py` | Check before a colour-rush game |
| 15 | Detector weights download into the repo root | ultralytics default | A `models` setting |
| 16 | The remote job and play-file option lists must be kept equal by hand | `remote/pc/jobs.py` | One list |
| 17 | `meta.yaml` is read only through OmegaConf, which the NumPy 1.26 environment may lack | `utils/meta.py` | Moot under [0016](../../Decisions/0016-one-numpy-2-environment.md) |

### Similar work, and what it suggests

- **Tracking.** Sports trackers that drop the Kalman motion model for expanding-IoU plus
  appearance (Deep-EIoU, 77.2 HOTA on SportsMOT) and add a global tracklet pass (GTATrack,
  first at SoccerTrack 2025) lead team-sport tracking. Worth a side-by-side with today's linker
  on play 1's switches when [tracking](../../Concepts/tracking.md) work resumes.
- **Cameras.** Field registration has moved to heatmaps of keypoints and line ends refined
  together (PnLCalib, extending "No Bells, Just Whistles"). It matches the plan's own football
  keypoint model ([0024](../../Decisions/0024-football-keypoint-model.md)); line ends could
  feed the paint solve.
- **Bodies.** SMPLest-X, which `05c` runs, is also the base of 2026 soccer work (SMART). A
  CVPR 2025 paper on players seen by several moving broadcast cameras fuses views by
  confidence, which is close to stage 5's filter. World-grounded video models (GVHMR, TRAM,
  PromptHMR) give smooth single-camera motion and could replace the synthetic gait the plan
  already removes.
- **Identity.** SoccerNet game-state pipelines name players as `08c` does (kit colour
  clusters, jersey OCR, a vote along each tracklet); one 2025 entry reads numbers with a
  vision-language model, a candidate where easyocr misses.
- **Football.** Little published work; a November 2025 detection and tracking dataset for
  American football players is the closest, its licence not checked.

## Learned

- The pipeline's resumability is its weakest part: markers know their stage but not what they
  depend on. The runner already solves this; porting the stages is the fix, not more `rm -f` lines.
- Game facts belong to the play, not to the code: one file, read once, passed down.

## In the code today

Fixes 1 to 5 on the branch `review/play-meta-and-pipeline-guards` (not merged). Issues 6 to 17:
nothing changed.

## Related

- [Pipeline runs and versions](../pipeline-and-versions.md) · **Concepts:** [Identity](../../Concepts/identity.md), [Census](../../Concepts/census.md), [Tracking](../../Concepts/tracking.md), [Cameras](../../Concepts/cameras.md), [Pose](../../Concepts/pose.md)
- **Decisions:** [0030](../../Decisions/0030-one-source-for-game-facts.md)
