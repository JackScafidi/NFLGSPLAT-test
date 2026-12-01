---
type: decision
status: accepted
date: 2026-11-30
---

# 0024: A YOLO model trained on football, with our own 17 points

## Context

Pretrained YOLO finds 17 everyday points: no feet, and five face points hidden by helmets.
Feet, hands and facing are goals of the project and have no other truth data. The owner can mark film
during the build only: once the pipeline is built there is no hand marking
([0023](0023-data-foundations.md), choice 5).

## Decision

Settled by the owner on 2026-11-30:

- **Train one YOLO model on the owner's marks**, test it on plays it never saw.
- **17 points:** helmet center, facemask, waist center, and left and right shoulder, elbow,
  wrist, hip, knee, ankle and foot. Foot is the ball of the foot. No heel or toe: on play
  1 a heel is 6 to 10 px from the ankle.
- **Its readings are weighed with the rest** (0023, choices 2 and 3).
- **Officials get their own YOLO model**, so they are not confused with players.
- **Frames are chosen at random** to cover every team and stadium.
- **In batches of about 10 frames,** from games not used yet, training and scoring after
  each; stop when the score stops improving. Four games with eight different teams are set aside at random,
  before any marking, for the final test only.

Also agreed the same day:

- Marks used to train are never used to test. Test frames are marked first, from blank, and
  show whether YOLO, the fit or the hips lose the foot.
- Three marks: seen; hidden but clear where; can't tell. A visible point is never left
  blank (that broke the first fine-tune's confidence).
- Every player in a frame is marked: an unmarked man is taught as background.
- Frames are drawn evenly from set, running, contact, pile and throw or catch moments, at
  random within each.
- Officials get a box each, and pretrained YOLO reads their bodies (they wear no pads or
  helmets; unchecked). The result shifts a reading's shares and deletes nothing. Seven a
  game is a check, like eleven a side.
- Keep exactly 17 so the pretrained layers may carry over: twelve points match, five take
  the face slots. Untested.
- Its weight comes from its error on the test plays, per point and camera. It replaces
  pretrained YOLO for players instead of adding to it: both read the same pixels.

## Rejected

| Option | Why |
| --- | --- |
| Train on the pipeline's own fits (`ft2`) | Circular: it learns our mistakes |
| A feet-only model beside pretrained YOLO | Cheaper to mark (6 points), but the owner prefers one model with all the points |
| A heel and a toe | Too close to the ankle and foot on this film |
| Every stadium at once (about 60 frames, 15 to 30 hours) | Nothing would show it helps until the end |
| Cover conditions instead of stadiums | A strange stadium could be missed; conditions only check the batches |
| One model with players and officials | Every frame needs both marked |
| Waist alone, without hips | Cannot show which way the body faces |

## Consequences

- Marking a frame is about 22 men and 374 points, half an hour from blank at 5 seconds a
  point, less with points pre-placed.
- Marks may be committed; frames may not.

## Related

- **Concepts:** [Pose](../Concepts/pose.md), [Feet](../Concepts/feet.md), [Head](../Concepts/head.md), [Hands](../Concepts/hands.md), [Referees](../Concepts/referees.md)
- **Findings:** [the fine-tune's confidence head collapsed](../Findings/pose/2026-09-24-the-fine-tunes-confidence-head-collapsed-on-the-endzone.md)
- **Decisions:** [0008: not by shirt stripes](0008-officials-not-by-shirt-stripes.md)
