---
type: spec
status: approved 2026-12-02 with decision 0028; built and tested on made-up data
date: 2026-12-02
---

# Play data format: design (stage 1)

Stage 1 of the [build stages](../plans/2026-11-30-foundations-build-stages.md): one folder per
play that says, for every joint on every frame, where it is, how good that is, what read it,
what weighed in and what moved it. Built from choices 1, 2, 3, 6, 11, 12 and 13
([0023](../../Decisions/0023-data-foundations.md), [0025](../../Decisions/0025-motion-choices.md),
[0027](../../Decisions/0027-play-data-choices.md)) and the Foundations plan's play data contract.

"Owner" marks what the owner chose. Everything else is Claude's proposal.

## Rules

- **Owner (choice 1):** store the facts; work the label out. No label is written to disk.
- **Owner (choice 2):** an error with direction. Blank until measured, never the detector's
  own confidence.
- **Owner (choice 3):** never average two possible places. Keep each path with its weight.
- Unknown is written as missing (null), never as a guess. Today's export knows no errors,
  cameras or shares, so those columns are empty for it.
- No pickles: Parquet and JSON only. A schema check runs on every write and every read. Any
  change to the columns bumps `format_version`.
- Field frame from `calibration/field_landmarks.py`: metres, origin at the centre of the
  field, +x toward the home end zone, +z up, turf at z = 0.

## Files in `<play-dir>/play_data/`

| File | One row per | Required |
| --- | --- | --- |
| `meta.json` | play | yes |
| `objects.parquet` | man, official or ball | yes |
| `joints.parquet` | frame × object × joint × path | yes |
| `names.parquet` | object × candidate name | no |
| `shares.parquet` | frame × object × joint × path × source | no |
| `moves.parquet` | frame × object × joint × path × step | no |
| `events.parquet` | event | no |
| `headings.parquet` | frame × man × camera | no |

A missing optional file means "not recorded", which is different from an empty one ("none").

### `meta.json`

`format_version`, `play`, `fps`, `first_frame`, `last_frame`, `field` (the frame above, in
words), `joints` (the 22 SMPL-X body joint names in order, then `ball`), `cameras`
(`["sideline", "endzone"]`), `clip_offset_frames`, `line_of_scrimmage_x` (or null),
`steps` (each step that may move a joint, in order, with its kind: `read`, `weigh` or
`rule`), `label_limits` (below), and `source` (git commit, settings, clip hashes; any may be
null).

### `objects.parquet`

`object_id` (int), `kind` (`player`, `official`, `ball`), `team` (or null).

### `joints.parquet`

| Column | Meaning |
| --- | --- |
| `frame`, `object_id`, `joint` | The key. `joint` is one of `meta.joints`; the ball's is `ball` |
| `path`, `path_weight` | 0 is the likeliest path. Weight null when there is only one |
| `x`, `y`, `z` | Metres, field frame |
| `cov_xx` … `cov_zz` | The error with direction: a 3×3 covariance in m², six columns. All null until measured |
| `read_sideline`, `read_endzone` | Did that camera read this joint on this frame. Null: not recorded |
| `gap_dx`, `gap_dy`, `gap_dz` | When both read it: the endzone's reading minus the sideline's, metres ([0028](../../Decisions/0028-play-data-format-questions.md)) |
| `gap_cov_xx` … `gap_cov_zz` | That gap's error, a covariance in m². Null until measured |
| `filled_by` | What supplied the value when no camera read it (`body_model`, `filter`, ...), or null |

### `names.parquet` (choice 11)

`object_id`, `roster_id`, `name`, `jersey` (0 is a number), `share` (null until measured).
Each man's shares add up to at most 1, and so does each name's across men.

### `shares.parquet` (choice 6, D)

`frame`, `object_id`, `joint`, `path`, `source` (`prediction`, `sideline`, `endzone`,
`turf`, ...), `share`. They add up to 1 for each joint, frame and path.

### `moves.parquet` (choice 6, B)

`frame`, `object_id`, `joint`, `path`, `step` (one of `meta.steps`), `dx`, `dy`, `dz` in
metres. Stage 2 fills it; stage 1 only defines and checks it.

### `headings.parquet` ([0028](../../Decisions/0028-play-data-format-questions.md), question 3)

`frame`, `object_id` (a man, never the ball), `camera` (or null: not recorded), `heading_rad`
(field-frame azimuth the head faces, `atan2(y, x)`), `pattern` (`nose_both_ears`,
`nose_one_ear`, `both_ears_no_nose`, or null), `keypoint_score` (the detector's own score, a
fact, never the error), `error_rad` (null until measured).

### `events.parquet` (choice 12)

`event` (`snap`, `set`, `release`, `catch`, `down`, `end`, ...), `frame` (may be fractional),
`error_frames` (or null), `source` (`film`, `typed`, `worked_out`).

## Labels, worked out on read

`labels(play_data, limits=None)` returns one label per joints row, in this order:

| Label | When |
| --- | --- |
| Unknown | Both `read_*` are null |
| Replaced | A camera read it and a `rule` step moved it more than `label_limits.moved_m` |
| Measured | Both cameras read it and the gap fits within its own error: `gᵀC⁺g` ≤ the χ² (3 degrees of freedom) at `label_limits.measured_level` (0.95), and no gap where the error is zero |
| Estimated | At least one camera read it (one camera, or two that disagree) |
| Bridged | No camera read it on this frame; the same object, joint and path is read before and after |
| Inferred | No camera read it, and not read on both sides |

Passing other `limits` changes the labels without rewriting the files (choice 1). The one
number the viewer shows for the error is the worst direction: the square root of the
covariance's largest eigenvalue, and the viewer draws which way it points: `error_direction()`,
that eigenvalue's eigenvector (NaN when the error is round).

## Today's export fits

`05k_render_hifi.py --export-joints` writes the viewer's JSON. Its mapping:

| Viewer JSON | Play data |
| --- | --- |
| `bodies[frame]` rows `[id, team, 22 joints]` | `joints`, path 0, reads, errors and fill all null |
| `teams` | `objects`, kind `player` |
| `names` (`"15 Patrick Mahomes"`) | `names`, jersey and name split, share null |
| `ball[frame]` | object kind `ball`, joint `ball` |
| `fps`, `frames`, `los` | `meta` |
| `gaze` (`{id: {frame: [heading, score]}}`) | `headings`, camera and pattern null (the export merged the cameras) |
| `cameras`, `look`, `eye` | Not play data: `cameras.npz` stays as it is; look and eye are rule output, a drawing choice |

So every row of today's export reads Unknown. That is the honest answer.

## Code

`nfl_gsplat/play_data/`: the schema, `write()` and `read()` (both check), `labels()`,
`error_m()`, `error_direction()`, and `from_viewer_json()`. Nothing in the pipeline changes in this stage.

## Passes when

- A made-up viewer JSON in today's exact shape converts, writes, reads back equal, and
  labels every row Unknown.
- A made-up filter result with errors, shares, moves, two paths and named events writes,
  reads back equal, and gets each label right.
- Each broken file is refused with a message naming the file, column and fix: shares not
  adding to 1, a covariance that is not positive semi-definite, an unknown joint or step,
  duplicate keys, a pickle.
- The real play 1 export converts once play 1 runs (stage 8).
- The owner reads the [reference page](../../Reference/play-data-format.md).

## Settled by the owner

1. ~~`measured_gap_m`~~ **Settled 2026-12-02 ([0028](../../Decisions/0028-play-data-format-questions.md)):**
   Measured when the gap fits within the two cameras' own errors, direction by direction. The
   gap is stored with direction and error; the format change is not yet made.
2. ~~The one error number~~ **Settled 2026-12-02 ([0028](../../Decisions/0028-play-data-format-questions.md)):**
   the worst direction, and the viewer draws which way it points.
3. ~~Gaze, look and eye~~ **Settled 2026-12-02 ([0028](../../Decisions/0028-play-data-format-questions.md)):**
   the gaze readings go in now, in their own table; look and eye stay out.

## Related

- **Concepts:** [Play data](../../Concepts/play-data.md), [Player body](../../Concepts/player-body.md), [Identity](../../Concepts/identity.md), [Play events](../../Concepts/play-events.md), [Ball](../../Concepts/ball.md)
- **Decisions:** [0022](../../Decisions/0022-camera-data-decides.md), [0023](../../Decisions/0023-data-foundations.md), [0025](../../Decisions/0025-motion-choices.md), [0027](../../Decisions/0027-play-data-choices.md)
