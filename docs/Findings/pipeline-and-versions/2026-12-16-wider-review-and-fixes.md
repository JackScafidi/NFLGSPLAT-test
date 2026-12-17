---
type: findings
date: 2026-12-16
subject: pipeline-and-versions
---

# Wider review: what was fixed before play 1 runs, and what is still open

A file-by-file review found defects on the live path that the
[review of the day before](2026-12-15-codebase-review-before-play-1-runs-here.md) missed. The ones
confirmed there are fixed with tests (PR JackScafidi/NFLGSPLAT-test#31); nothing was run on footage.

## Tried

Gemini (`gemini-4-hydrogen-xhigh`, read-only) read 14 areas of the code; Claude checked findings
against the cited lines before fixing. `scripts/08*`-`09*` and `pipeline_play.sh` with `configs/` and `envs/` were read last, after
Gemini's quota came back.

## Measured

CPU suite on `main`: 1 failure (`test_settings`, shell exports, in a scratch worktree; it passed on
the branch). On the branch after the wiring: 2298 passed, 1 failure from the new `WEEK` option,
fixed. Tests of the touched modules pass after the last fixes; most new tests were checked to fail
on the old code.

**Fixed**

| Where | Defect |
| --- | --- |
| `identity/exclusive`, `roles`, `05k`, `08c`, `08n` | Any name starting with "P" (Patrick Mahomes) counted as an unnamed `P<id>` placeholder |
| `identity/roles` | Grouped by the stale `track_id`; a team of "?" counted as the defence |
| `tracking/pair_by_appearance` | Smoothing averaged a track's ends with zeros, dragging them toward the field's centre. Pairing thresholds were set with this in place: re-measure on play 1 |
| `render/offfield_rule`, `play_timeline` | Officials and endzone-only bodies keyed by `track_id` after relabels |
| `render/endzone_only_rule` | Index error past the sideline clip; the pre-snap join looked the wrong way |
| `render/timeline` | Views looked up by array index instead of frame number |
| `render/play_timeline` | A corrupt identity cache read as no teams and no line of scrimmage |
| `render/ball`, `pose/pose_prior`, `pose/fit_mono2d` | Laces underneath; wrapped rotations mixed; heading scored on a view with no joints |
| `calibration/calibrate_clip` | With no camera found, the quarter-turn retry recursed without end |
| `calibration/field_detect` | Player boxes as an array raised |
| `05r`, `07l` | "Nothing to fit" failed the pipeline; `--lo` with `--hi` crashed |
| `05c`, `05m`, `05p` | Checkpoint written in place; `--append` dropped the other camera's rows; offset 0 without `05n`'s cache |
| `tracking/relabel`, `jersey_ocr` | Dropped twin poses kept under id -1; a machine path in an error; an unopenable clip read no numbers silently |
| `remote/pc/jobs` | Attachment digests not checked |
| `fetch_nflverse_rosters`, `07m`, `diag_calib` | Defaults ignored the settings (diagnostic frames went to `/tmp`) |

## Fixed from the last two areas

`08y` crashed when the passer went unposed for two frames; `09k` on a null down frame; `08p`
looked keypoints up by the wrong id; `08n` failed when bodies only stood still after the snap;
`09c` applied the clip offset twice and `09e` handed `08za` frames on the wrong clock; `09l` saved
a model NumPy 1 could not load; the endzone stage ignored `GRID_PX`; `--fresh` reused old rendered
frames and old-id keypoints; the example `results_url` was one the PC refuses. No script has been run on a play.

Left to other open pull requests: the season, names kept by cut tracks, `08v`'s sideline rule and
`08c`'s stale ids. Still open: `tracks.parquet.preswitches` is overwritten on a resumed switches
stage, `envs/environment_smplx.yml` lacks imageio, and the render never reads 08f's teams.

## Open: read in the code, not fixed

- Legacy `04_process_play` path: `run_autocalib.py:329` gives the detector RGB, not BGR;
  `run_pose.py:189` pads crops but maps back to unpadded boxes, `:194` takes SMPLest-X's first 22
  joints as SMPL-X's; `temporal_smooth.py:138` leaves long gaps 0 instead of NaN.
- `fit_shape.py:127` fails with a CUDA model. `play_timeline.py:1097`: `--stitch` drops the
  clipped exclusions. `clip_offset.py:58` groups by `track_id` (equal at its stage today).

## Open: reported by Gemini, not checked

Calibration ones need footage to show a fix is better.

| Area | Lines |
| --- | --- |
| Calibration | `joint_solve.py` 150, 584, 601; `grid_fit.py:46`; `endzone_paint.py` 256, 574; `from_paint.py` 321, 422, 471; `endzone_mosaic.py:67`; `run_autocalib.py:126`; `field_model_fit.py:468`; `endzone_refine.py:159`; `cross_cam_calib.py:222`; `field_homography.py:73`; `track_homography.py:97`; `fuse_pretrained.py:138` |
| Identity, tracking, ball | `exclusive.py:59` (three claims); `jersey_vote.py:313`, `merge_cameras.py:88`, `resolve.py:92` (old path); `assign_stage.py` 178, 228; `torso_colours.py:97`; `split_by_kit.py:66`; `contact_links.py:235`; `kalman_3d.py` 167, 179, 180; `detect_ball.py:68`; `ball_asset.py:73` |
| Render, compositing, field | `generic_assets.py:43` and `ball_asset.py:73` (SH colours); `procedural_field.py:187` (numbers' rotation); `fit_appearance.py` 73, 93; `preview_cpu.py:122`; `merge_ply.py:176`; `render_gsplat.py:88`; `trajectory.py:61`; `train_field.py:107`; `align_video.py:175`; `lhm_wrapper.py:186`; `build_one.py:57` |
| Remote | `snapshot.py:65` (secret patterns); `worker.py:198`; `receive.py:159`; `agent.py:132`; `store.py:115`; `results.py:65`; `outgoing.py:53`; `cli.py` 130, 181; `jobs.py` 73, 139 |
| Runner, scripts | `pipeline/runner.py` 253, 261; `cli.py:56`; `05i:222`, `05k:327`, `05n:83`, `05o:109`, `05p:845`, `05q:133`, `05u:133`, `05d:217`; `07c:103`, `07d:140`, `07g:184`, `07k:84`, `07m` 62, 113; `06c:162`; `fetch_roster.py:68`; `landmarks/train.py:25` |

## Learned

- Gemini's "blocker: Windows line endings break `eval`" is false: Git Bash drops the `\r`.
- "Unconfident joints are NaN" is false: `coco_to_body` fills zeros.
- One-word string tests (`startswith("P")`) and two ids for one body (`track_id`,
  `global_player_id`) produced most of the confirmed defects.

## In the code today

The fixes are on `review/play-meta-and-pipeline-guards`, not merged.

## Related

- [Pipeline runs and versions](../pipeline-and-versions.md) · **Concepts:** [Identity](../../Concepts/identity.md), [Tracking](../../Concepts/tracking.md), [Cameras](../../Concepts/cameras.md), [Render and viewer](../../Concepts/render-and-viewer.md)
- **Decisions:** [0030](../../Decisions/0030-one-source-for-game-facts.md)
