---
type: findings
date: 2026-09-11
subject: rulers
play: play 1 unless it says otherwise
---

# Counting bodies per team: the ruler, and what it says

Moved word for word. [Rulers (how results are measured)](../rulers.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

## Counting bodies per team: the ruler, and what it says (2026-09-11)

Eleven a side is the one number in this problem that is known without labelling
anything, and nothing was checking it. Per frame, from the snap onward, play 1
draws |KC - 11| + |BAL - 11| = 2.9 bodies wrong on average, and exactly eleven a
side on 2 frames of 361. The median hides two different faults pulling opposite
ways:

- AT THE SNAP Kansas City is three short. The sideline detector has 8 boxes for
  their 11 players; the endzone camera has 11. The men it loses are the linemen
  in the pile at the line of scrimmage. The render can only draw what the
  sideline tracks, so those three are simply absent.
- LATER IN THE PLAY both teams run one or two OVER, as the tracker re-acquires a
  player under a new id and both are drawn.

Tried and rejected (2026-09-11): keeping an id beyond its sideline span wherever
the sideline has no body within 1.2 m of it. It is the right idea for the first
fault -- four Kansas City players are seen by the endzone through a sideline gap
-- but it admits a ghost for every player it recovers: 2.93 -> 3.01. The
capability stays in endzone_only_rule (side_ground=), unused.

The honest read: the count is limited by the sideline DETECTOR's recall in the
trenches, which is upstream of everything in the render. That is the next place
to look, not the render's rules.

Measured there (2026-09-11, yolov8x at imgsz 1920 on play 1's sideline, twelve
frames): person boxes at the detector's 0.35 threshold against lower ones --

    frame   0.35  0.20  0.15  0.10
    160-400  19-23  19-26  19-26  19-27   (the play: 22 players + 2-4 officials)
    440-600  26-42  28-54  31-63  34-76   (the camera pans, the crowd enters)

At frame 300, the snap, the two boxes that appear only below 0.35 are a Kansas
City lineman half hidden behind another, at confidence 0.17 and 0.13 -- exactly
the men the census says are missing. But a blanket threshold drop is not the
answer: late in the play it triples the detections as the sideline crowd comes
into frame. The shape of the fix is to fill the GAPS OF EXISTING TRACKS: where a
track has no box on a frame inside its own life, look for a low-confidence
detection near where the track should be, and take it only there. That keeps the
threshold high everywhere else and creates no new identities.
