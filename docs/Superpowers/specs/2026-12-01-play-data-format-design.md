---
type: spec
status: draft, under discussion with the owner; nothing built
date: 2026-12-01
---

# Play data format: design (stage 1)

Stage 1 of the [build stages](../plans/2026-11-30-foundations-build-stages.md). The owner
asked to discuss it before building. **Where it stands: choice 1 below was put to the owner
on 2026-12-01 and is not answered. Choices 2 to 5 have not been put to the owner.**

## What stage 1 is

A fixed layout for one play's results, and four small pieces of code: a writer, a reader, a
checker that refuses a bad file, and a converter for today's export. It tracks nothing and
changes nothing on screen. Every later stage writes to it or is judged from it.

**Today:** results sit in about ten stage files (`cameras.npz`, `tracks.parquet`,
`poses_*.json` and `identity_resolved.pkl`, which are pickles tied to one NumPy, `ball.json`
and others). The viewer's export (`05k --export-joints`) holds 22 joint positions per man and
frame, the ball, cameras, names, gaze and look: no error, no source, no shares.

**Passes when** (from the plan): today's export and a made-up filter result both fit, and a
reader checks them. **Risk:** fixing a format too early.

## What one joint on one frame stores

Made-up numbers, from the example in [0025](../../Decisions/0025-motion-choices.md), choice 6.

| Stored | Example | Settled in |
| --- | --- | --- |
| Who, when, what | KC #10, frame 394, waist center | |
| Position along x | 10.24 m | |
| Error, with direction | 8.9 cm along x, its own size the other ways | 0023, choice 2 |
| Read by | sideline, endzone | 0023, choice 1 |
| Shares | prediction 19 %, sideline 76 %, endzone 5 % | 0025, choice 6 |
| Moved by | nothing after the filter | 0023, choice 1; 0025, choice 6 |

The label (measured, estimated, bridged, inferred, replaced) is worked out from these, never
stored as the truth. Unknown is blank, never 0: today's export will be mostly blanks.

## What was found

The Foundations plan has an older format (a folder: `meta.json`, `objects.parquet`,
`trajectories.parquet`, `keypoints.parquet`, `body_params.npz`, `events.json`,
`cameras.npz`). It breaks settled choices in five places:

| Older format | Settled since |
| --- | --- |
| One confidence number and a source per value | Facts, and an error with direction (0023, choices 1 and 2) |
| One path per man | Several paths with weights (0023, choice 3) |
| One name per man | Shares across names (0027, choice 11) |
| An event's frame, detected or typed | A time with an error (0027, choice 12) |
| Heels and toes | 17 points, the ball of the foot ([0024](../../Decisions/0024-football-keypoint-model.md)) |

Its rules that still hold: one field frame written down once, no pickles, checked on write,
the format version goes up on any change.

## Calls told to the owner, open to objection

- **A folder per play, not the one file the build plan says.** Separate tables let the viewer
  skip what it does not need. The plan's row changes once the owner agrees.
- **Every camera reading is kept,** with its weight and shares: choice 3 says never drop one.

Size, on made-up data (420 frames, 29 men, 22 joints: 267,960 joint-frames): position and
six error numbers take 14.3 MB as Parquet, 8.8 MB as NPZ; six shares each 5.8 MB as NPZ. What
nine steps each moved takes 43 MB, likely a ceiling, because random numbers compress badly.
Readings were not sized.

**Not yet told:** the viewer is not switched over in stage 1 (stage 18 is the view); Parquet
and NPZ only (`h5py` and `zarr` are not installed); time is the sideline's frame number,
with the offset between clips stored as a fraction of a frame.

## The five choices

### 1. Which points it holds (put to the owner, not answered)

The 17 points are what we read. The 22 joints are today's body skeleton. Today's detector
reads 12 of the 22, and three more are middles of its points: pelvis (hips), neck (shoulders)
and head (face points, which helmets hide) (`pose/coco.py`). The 17 points would cover about
16, the foot, waist and head only roughly (a helmet center is not the skull joint). The spine
(3) and collars (2) have no point in either, the neck only that middle, and the facemask has
no joint. (The owner was first told six joints are never read by any detector; the neck's
middle was missed.)

| Option | For | Against |
| --- | --- | --- |
| A. The 17 only | Every number rests on a reading | Today's export does not fit; no body to draw |
| B. The 22 only (today) | One skeleton; the viewer works | The body model's guess looks like data; no facemask |
| **C. Both, kept apart** (recommended) | The 17 are the data, the 22 a body fitted to them; the gap shows how far the model bends the data | Two answers for one knee |
| D. Any named point | A new point needs no format change | Files stop being alike; a misspelling becomes a point |

**Strongest case against C:** someone will use the body's knee as the reading. So the rule is
written in: the 17 are the data, the 22 are the picture. To settle with C: today's export has
only the 22, so its 17 are blank rather than copied across.

### 2. Hands (not put yet)

The goal names hands; both lists stop at the wrist. The Foundations plan asks whether a
hand-center per hand is enough. Finger poses are not planned (build stages).

| Option | For | Against |
| --- | --- | --- |
| A. Wrist only | Nothing new | The goal is not met |
| B. A hand center from the fitted body | Costs nothing | Inferred on every frame |
| C. A hand point in the owner's marks | A reading | Reopens the 17 of 0024, kept at 17 so the pretrained layers may carry over |
| **D. A place for it, blank until something reads it** (leaning) | No format change later | Empty at first |

### 3. A second possible path (not put yet)

Where two men could be swapped, 0023 choice 3 keeps both paths with weights.

| Option | For | Against |
| --- | --- | --- |
| A. The likelier path only | Simple | Loses what choice 3 says to keep |
| **B. Whole paths, each with a weight per frame** (leaning) | What the filter produces; the reader takes the likelier by default | Longer tables |
| C. A second place per joint | Compact | Mixes one path's knee with another's hip |

### 4. An error shared by all men (not put yet)

A camera 10 cm off moves a receiver and his defender together: each place is wrong, the gap
between them is right.

| Option | For | Against |
| --- | --- | --- |
| A. Inside each joint's error | One number to read | The gap between two men looks worse than it is |
| **B. Stored apart, per camera and per man, added when asked** (leaning) | Gaps and places both right; the filter estimates it anyway (0025, choice 15, addition 5) | A reader that forgets to add it looks too sure |

### 5. Meters or yards (not put yet)

| Option | For | Against |
| --- | --- | --- |
| **A. Meters stored, yards worked out on request** (leaning) | The code and every settled number are in meters | A step between our files and league tracking |
| B. Yards stored | Same as league tracking | Every threshold and check is in meters |
| C. Both | Nothing to convert | Two copies can disagree |

## Next

Get the owner's answer to choice 1, then 2 to 5, one at a time. Record each answer and why
here. Then finish this design, get it approved, write the plan, and build on its own branch,
tests first, shown before stage 2.

## Related

- **Concepts:** [Play data](../../Concepts/play-data.md), [Hands](../../Concepts/hands.md), [Render and viewer](../../Concepts/render-and-viewer.md)
- **Decisions:** [0022](../../Decisions/0022-camera-data-decides.md), [0023](../../Decisions/0023-data-foundations.md), [0024](../../Decisions/0024-football-keypoint-model.md), [0025](../../Decisions/0025-motion-choices.md), [0027](../../Decisions/0027-play-data-choices.md)
- **Session:** [journal, 2026-12-01](../../Journal/2026-12-01-stage-1-under-discussion.md)
