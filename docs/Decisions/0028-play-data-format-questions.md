---
type: decision
status: accepted
date: 2026-12-02
---

# 0028: Play data format: what Measured means, the error number, gaze

## Context

The three questions the [play data format spec](../Superpowers/specs/2026-12-02-play-data-format-design.md)
left for the owner. The owner settled them one at a time on 2026-12-02; the options that lost stay here with
why.

## Decision

### 1. When two cameras agree (settled 2026-12-02: C)

**Measured on play 1** ([the endzone camera wanders in depth](../Findings/cameras-and-sync/2026-09-18-the-endzone-camera-wanders-in-depth-the-per-frame-veto.md)):
the two cameras' ankle points are 0.40 m apart (median) before the snap and 0.98 m during the
play. The endzone camera's depth walks by up to 1.4 m.

| Option | For | Against |
| --- | --- | --- |
| A. A fixed 0.10 m | Simple; works with one gap number | Same for every joint and direction: rejects normal depth wobble, passes a small gap where the cameras should agree tightly. Puts a precision claim in the label |
| B. A fixed 0.50 m | Matches today's cameras before the snap | Measured then only means "within half a metre" |
| **C. Within their own errors** | Fits [0023](0023-data-foundations.md): the label says how, the error says how good. Catches a wrong pairing or camera pose. Checks the errors themselves | A format change; nothing is Measured until the errors are measured |

Measured: both cameras read the joint, and the gap between them, direction by direction, is no
bigger than their own measured errors allow. The gap is stored with its direction and its
error. Until the errors are measured, such a joint reads Estimated, with the reason, never
Measured by default. A two-camera reading with large errors can be Measured; its error number
shows it is weak.

### 2. The one error number the viewer shows (settled 2026-12-02: C)

The error is stored with direction (0023, choice 2). For a joint 0.5 m off along the field and
0.1 m across and up:

| Option | Shows | Against |
| --- | --- | --- |
| A. Worst direction | 0.50 m: within that whichever way you look | The viewer cannot say which way the doubt points |
| B. Average (RMS) | About 0.30 m | Hides the weak direction, which is the one that decides who beat whom down the field |
| **C. Worst plus its direction** | 0.50 m, and the 3D view draws which way it points | More viewer work |

The number is the square root of the error's largest eigenvalue; its direction is that
eigenvalue's eigenvector. Only the drawing is new: the format already stores the direction.

### 3. Gaze, look and eye (settled 2026-12-02: B)

Today's viewer export carries `gaze`, the head's heading read from the nose and ears on each
camera, and `look` and `eye`, a first-person view made by rules (the torso's facing plus a
head turn toward what the man is assumed to watch). On play 1 the gaze readings are mostly
wrong on helmets 8 to 21 px tall: the sideline's one-ear case is 118 degrees off (median); only
the sideline's facing-away (8 degrees) and the endzone's one-ear (26 degrees) cases read
(`nfl_gsplat/pose/head_yaw.py`).

| Option | For | Against |
| --- | --- | --- |
| A. None now; a heading table once a head model reads well | Stores no numbers known to be wrong; the keypoints are kept anyway | The problems stay hidden until then |
| **B. Gaze readings now; look and eye stay out** | Every reading is in the play data from the start, with its camera and how it was read, so its problems can be measured and worked on | Most of what it stores today is wrong |
| C. Positions only, for good | Simplest | Where a man looks matters to the play |

**The owner's reason:** work toward every problem we can see now, instead of finding them as
we go. `look` and `eye` are rule output, so under [0022](0022-camera-data-decides.md) they stay
a drawing choice of the viewer. A heading's error stays blank until measured, like a joint's.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md)
- **Decisions:** [0022](0022-camera-data-decides.md), [0023](0023-data-foundations.md), [0027](0027-play-data-choices.md)
