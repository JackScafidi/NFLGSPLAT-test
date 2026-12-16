---
type: reference
date: 2026-12-02
---

# Play data format

How to read and write a play's data. Why it looks like this is in the
[design](../Superpowers/specs/2026-12-02-play-data-format-design.md). Format version 1.0.

## Read one

```python
from nfl_gsplat import play_data

d = play_data.read(play_dir / "play_data")   # refuses a broken or unexpected file
d.joints                                     # one row per frame, object, joint and path
play_data.labels(d)                          # Measured, Estimated, Bridged, ... per row
play_data.error_m(d.joints)                  # worst-direction error in metres, NaN if unmeasured
play_data.error_direction(d.joints)          # which way that worst error points (dir_x, dir_y, dir_z)
d.headings                                   # where each man's head faces, per camera reading
```

Labels are worked out each time, from the facts in the files. To see them under another
level, pass it: `play_data.labels(d, {"measured_level": 0.99})`. Nothing is rewritten.
Measured means both cameras read the joint and their gap fits within their own errors
([0028](../Decisions/0028-play-data-format-questions.md)); until the errors are measured, no
joint is Measured.

## Write one

Build each table with `play_data.coerce(name, df)`, the meta with `play_data.make_meta(...)`,
then `play_data.write(PlayData(...), out_dir)`. It checks everything before it writes and
names the file, column and fix of the first problem.

The write is all or nothing. Every file goes first into a hidden `.play_data.staging-*`
folder inside `out_dir`, which is then renamed `.play_data.commit-*` and its files swapped
in. A crash before the rename leaves the old files whole (`read()` skips the staging folder
and the next write removes it); a crash during the swap leaves the `.play_data.commit-*`
folder, and `read()` refuses the play until it is written again with `overwrite=True`.

Today's viewer export converts with `play_data.from_viewer_json(json.load(f))`. It knows no
cameras, errors or shares, so every row reads Unknown. Its `gaze` becomes `headings`, with
the camera unknown (the export merged them); `look` and `eye` are left out.

## The files

| File | One row per | Holds |
| --- | --- | --- |
| `meta.json` | play | Version, play, fps, frames, field frame, joint names, steps, label limits, source |
| `objects.parquet` | man, official or ball | Kind and team |
| `joints.parquet` | frame, object, joint, path | Position, error with direction, which cameras read it, the gap between them and its error, what filled it |
| `names.parquet` | object, candidate | Name, roster ID, jersey, share |
| `shares.parquet` | frame, object, joint, path, source | How much each source weighed |
| `moves.parquet` | frame, object, joint, path, step | How far each step moved it |
| `events.parquet` | event | Time in frames, its error, its source |
| `headings.parquet` | frame, man, camera | Where the head faces, how it was read, the detector's score, its error |

The last five are optional: missing means not recorded, empty means none.

- Field frame: metres, origin at the centre of the field, +x toward the home end zone, +z up,
  turf at z = 0.
- Missing values are null, never a guess. An error stays null until it is measured.
- No pickles. A `.pkl` in the folder is refused.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md)
- **Decisions:** [0023](../Decisions/0023-data-foundations.md), [0025](../Decisions/0025-motion-choices.md), [0027](../Decisions/0027-play-data-choices.md), [0028](../Decisions/0028-play-data-format-questions.md)
