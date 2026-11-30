---
type: findings
date: 2026-09-12
subject: rulers
play: play 1 unless it says otherwise
---

# The census was scoring the aftermath; no detector or pose model splits the pile

> **Corrected later:** the snap is not at frame 300, so 'live' numbers on 300-483 are mostly pre-snap. See [The snap was never at 300: the live window retracted, the crowd as ruler](../ball-and-play-events/2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md).

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 1 of 32 of one long entry · [after](../tracking-and-pairing/2026-09-13-snap-deficit-the-ghost-rule-and-dedupe-measured-and-rejected.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

## The census metric was scoring the aftermath (2026-09-12)

`|KC-11| + |BAL-11|` has been averaged from the snap to the END OF CLIP, and roughly half of it is the
post-play crowd rather than a defect:

    window                frames   KC mean   BAL mean   error   exactly 11/11
    current metric           360      11.5       12.0    2.82      10 of 360
    the play only (300-460)  160      11.1       11.7    1.98       9 of 160
      the snap  (280-340)     60       8.9       11.7    2.85       0 of  60
      the run   (340-460)    120      11.8       11.8    1.79       9 of 120
    after the whistle        100      12.8       12.6    3.46       1 of 100
    late (560-660)           100      11.0       11.7    3.52       0 of 100

So play 1's real body-count error is **1.98 a frame, not 2.84**, and every figure quoted above (2.95,
2.94, 2.84) includes 200 frames of players and staff walking onto the field after the whistle. Score the
play, not the aftermath. **The snap remains the one phase this does not explain away** -- KC 8.9 against
a truth of 11, 0 of 60 frames correct -- and that is the pile, whose only surviving route was a detector
that separates overlapping bodies in the sideline view.

**That route is closed too, and the film closed it.** Projecting the six Kansas City men the endzone
resolves in the line box but the sideline does not, onto the sideline plate at frame 300, and drawing
every box the detector actually found: **not one cross lands on bare grass.** id 74's falls on a lineman
already boxed twice; 38 and 22 land in the overlapping tangle of boxes 17, 25 and 82; 86 and 37 land on
bodies inside boxes 11 and 17; id 9's lands at the feet of a man the detector did find. The sideline
detector is not MISSING these men -- it is **merging** them, because from the sideline the line of
scrimmage is viewed edge-on and several players occupy one box. The endzone's extra resolution comes
from seeing that same pile face-on, not from a better detector.

So no detector threshold recovers them: separating bodies that overlap this completely needs instance
segmentation or a pose-driven split of a shared box, which is a different project, not a tuning change.

**The pose model was the cheap version of that split, and it does not reach them either.** 05m already
runs `yolov8x-pose.pt`, and a pose model returns one skeleton per person it finds, so a skeleton inside a
merged box would be the split for free. Tested per man at the snap: of the six Kansas City men the
endzone resolves and the sideline lacks, exactly **one** (id 38) has a pose skeleton nearer than any
existing box. No `-seg` weights are on disk, so true instance segmentation is a download plus rework of
every box-keyed stage downstream.

**A correction to my own first reading of that test.** The single-frame version appeared to show three of
the six "already inside a tracked box", which would have meant the men were detected and merely
unmatched -- a pairing problem, not a detection one. That was a pixel-versus-field artifact: it measured
to a box's bottom-centre in pixels, while a merged box yields **one** id and therefore **one** ground
point, so a cross can land inside a box with no separate body there at all. Repeating it on the field,
across frames 280-345: **69 of 72** missing-KC instances have no sideline body within 0.6 m under any id
or team, and only 3 do. The men really are absent from the sideline's body set, exactly as merging
predicts, and the closure stands.
