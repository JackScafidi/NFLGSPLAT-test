---
type: decision
status: accepted
date: 2026-11-30
---

# 0023: Data foundations, settled before real footage

## Context

[0022](0022-camera-data-decides.md) says the camera data decides. These five choices say
how. The owner settled them one at a time, before play 1 runs on this PC; choices 6 to 15
are in [0025](0025-motion-choices.md) and [0027](0027-play-data-choices.md). Each entry keeps the options that
lost and why.

## Decision

### 1. What counts as measured (settled 2026-11-30: C)

| Option | For | Against |
| --- | --- | --- |
| A. One label per joint | Simplest | A one-camera knee looks as good as a two-camera knee |
| B. A label per joint and direction | Shows the weak direction | Cameras pan and look at angles, so it is approximate |
| **C. Store the facts, work the label out** | Nothing is lost; a label's meaning can change without a rerun | The label rule must be written and tested; a bigger file |

Facts per joint and frame: which cameras read it, what filled in the rest, and which
later steps moved it and how far.

| Label | Meaning |
| --- | --- |
| Measured | Two cameras read it and agree within a set limit |
| Estimated | Worked out from one camera, or from readings and other evidence |
| Bridged | Not read on that frame, worked out from readings before and after (added with choice 2; agreed) |
| Inferred | No camera read it, and no readings support it on both sides |
| Replaced | It was read, then overridden |

**The owner's correction:** that both cameras rarely see a man does not mean his position
cannot be worked out from the rest of the information. So a label says **how** a position
was found and the error (choice 2) says **how good** it is. They are separate: an
estimated position may be as accurate as a measured one, and must never be treated as
worse for its label alone.

### 2. How error is stored (settled 2026-11-30: C, with direction)

| Option | For | Against |
| --- | --- | --- |
| A. High, medium, low | Easy to read | Cannot weigh readings; arbitrary cutoffs |
| B. One distance | Simple, can be checked | 5 cm one way and 35 the other both become 20 |
| **C. An error with direction** | Matches how cameras work; weak readings from different angles combine | More to store and to get right |

The viewer shows one number worked out from C. The numbers come from hiding a camera
where two see a man, never from the detector's own confidence, and stay blank until
measured. That test uses men in the open, so piles need their own, larger error.

**The owner's idea for piles: work from both ends.** Follow each man from the snap into the
pile, and follow him backwards from where he is next seen clear. Join the two into one
continuous path. It also settles who is who: the two directions must agree. Nothing in
the code or the findings does this: tracks run forwards, gaps are straight lines, and
`tracking/contact_links.py` only proposes links from a lost track to a new one.

- **Review of the idea:** strong for who is who and for short piles. The error must grow
  from each end to the middle, where nothing was read: a smooth path misses a shove.
- **Limits:** the clip may end before men get up. Two similar men can swap inside and come
  out crossed, so the path keeps both possibilities until a number or kit settles it.
- **Other evidence inside:** a helmet, limb or number glimpsed; the pile's outline in each
  camera; two men cannot share a spot; eleven a side.
- **Test:** hide stretches of 10 to 60 frames of men seen throughout, in the open and in
  contact. It must beat a straight line and forwards only.

It is stage M6 of the plan.

### 3. When a reading may be thrown out (settled 2026-11-30: C, never; weigh it)

| Option | For | Against |
| --- | --- | --- |
| A. Rules may drop readings (today) | Removes junk, such as KC #71's false 314-degree spin | Deletes real men: two rules removed the same linemen (8.9 men at the snap, 10.8 without) |
| B. Only camera evidence may drop one | Follows 0022 | No answer for a good reading on the wrong man |
| **C. Never drop, only weigh** | Nothing is lost; a later reading can raise the weight again | A run of readings on the wrong man agrees with itself |
| D. Sort by cause (poor, wrong man, not a player) | Treats each error as what it is | The owner: too discrete; the sorting itself can be wrong |

**How C answers its own objection:** a reading's weight is shared across every man it could
belong to, plus "no player", and the shares add up to one. Motion from both ends, kit,
number, the other camera and eleven a side all move the shares, so a wrong run is judged
by more than its own agreement.

- **Do not average two possible places.** If he is at one spot or another, the middle is
  where nobody is. Keep both paths with their weights; the play data shows the likelier one
  and lists the other.
- **Weights never reach zero,** but a reading far from everything else counts very little.
- **It starts at the detector's floor.** Boxes under 0.35 are cut before tracking today, and
  lowering that everywhere brings in the crowd (42 people to 76 in one frame). Keep the low
  ones with a low weight, and let distance from the field lower it further.
- The joint fit already weighs softly (`soft_l1`). Placement and identity use hard rules, so
  that is where this is new work.

### 4. Feet and the turf (settled 2026-11-30: a baseline, then C)

| Option | For | Against |
| --- | --- | --- |
| A. Always pinned (today) | Never floats | No jump, dive or leaping catch |
| B. Two cameras decide, one assumes turf | Jumps where both see them | A hard switch, so men pop up and down |
| **C. The turf is always evidence, weighed** | No switch; one camera can read a jump when the path is known from both sides | Small errors may float a man |
| D. Cameras only | Purest | One camera cannot read height and depth together |

**The owner's baseline, before C:** at a moment before the snap when a man is not moving,
both feet are 0; for a man in motion, his planted foot. From there heights are changes.

- **Firm, not exact (the owner: about 2 cm of give).** Exactly 0 would make one lifted foot
  or bad reading the truth for the whole play.
- **The ball of the foot is 0, not the ankle** (the owner; the sole where need be). In the body
  model that is the sole under the foot joint, which sits 2 cm above it.
  Each foot keeps its own ankle height in his stance. On the site's data, 334 to 378,
  ankles stand at 13 cm (9 to 21), where the code assumes 8 for both (`ANKLE_Z_M`). At 22
  degrees down (sideline) and 11 (endzone), 5 cm of height is 12 and 27 cm of depth, so
  this corrects positions too.
- **Still is read, by degree,** not assumed: a frame counts by how still the readings are.
  A planted foot is one whose own reading is still while his hips move. Only its height is
  set, never its place on the field (0022: no foot lock).
- **Solved for all 22 together,** to separate the camera's share from each man's. The
  camera's share fades as it pans; later still feet, and men standing after the whistle,
  refresh it.
- **Then weighed:** turf (strong), each camera's height with its error, gravity in the air.
  Many men rising together points at the camera.
- **Limits:** one-camera men rely on the shared part; a clip that starts at the snap has no
  baseline moment; the field is taken as flat (a rough check on play 1 found no crown).

### 5. How a change is judged (settled 2026-11-30: marks once, then automatic)

The owner: marking film by hand is acceptable at the start, for a baseline. Once the
pipeline is built there is **no hand marking**.
The model those marks train is [0024](0024-football-keypoint-model.md).

| Judge | Job |
| --- | --- |
| Hand marks (build only) | The truth. Kept afterwards as a permanent test |
| Hidden readings | The everyday test of every change |
| [NFL tracking data](../Reference/nfl-tracking-data.md) (2022 weeks 1 to 9 match NFL+ film; not downloaded) | Positions, names, counts, the ball, snap, release and catch times, with no marking |
| Keypoints, eleven a side, smoothness | Warnings only |

Also agreed: tune on one play and judge on another; a gain smaller than the noise counts as
none. Marking ends when the automatic judge predicts its own error on an unseen play
(two-thirds of marks inside it, 95 % inside twice it). After that an unsure man is kept
with a larger error, and a play with a broken basic (cameras off the paint, a count far off) stops and says why. A
count of 10 or 12 is not one: eleven is evidence ([0027](0027-play-data-choices.md), choice 10).

**Fully built means nothing typed** (the owner, 2026-11-30: A). Two clips in, league data
allowed. Rejected: B, corrections allowed (hand work creeps back and failures get patched);
C, no league data (no names, heights or line of scrimmage). During the build a correction
is allowed but saved and counted. It is built when that count is zero on plays it has
never seen. Today's typed inputs: offense, line of scrimmage, kicking play, uniform colors,
release, catch and down frames, passer, receiver, throwing hand, merged IDs, dropped rows.

## Consequences

- Only 12 of the 22 exported joints can be read by the present detector (shoulders,
  elbows, wrists, hips, knees, ankles). The others come from the body model.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Placement](../Concepts/placement.md), [Pose](../Concepts/pose.md)
- **Plan:** [build stages](../Superpowers/plans/2026-11-30-foundations-build-stages.md)
