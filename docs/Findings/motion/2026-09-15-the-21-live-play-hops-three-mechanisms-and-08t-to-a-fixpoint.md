---
type: findings
date: 2026-09-15
subject: motion
play: play 1 unless it says otherwise
---

# The 21 live-play hops: three mechanisms, and 08t to a fixpoint

> **Corrected later:** the snap is not at frame 300, so 'live' numbers on 300-483 are mostly pre-snap. See [The snap was never at 300: the live window retracted, the crowd as ruler](../ball-and-play-events/2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md).

Moved word for word. [Motion and smoothness](../motion.md) · part 11 of 32 of one long entry · [before](2026-09-15-the-jitter-is-in-the-limbs-a-gaussian-on-them-and-joint-limits.md) · [after](../pose/2026-09-15-hard-hinge-bounds-inside-the-fit-they-win-then-lose-on-one.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**The 21 live-play hops: three mechanisms, traced by stage (2026-09-15).** None is a camera handover.
Stage trace on ids 1, 40, 161 (raw sideline, raw endzone, sideline after the depth snap, drawn):

  1. **id 1 at 415-420**: the raw sideline point sits still at y +5.9; at 420 the DEPTH SNAP slides it
     2.0 m along its ray to y +3.0 with no endzone row of its own -- a same-team body happened to lie
     on the ray -- and the smoother spreads that into a 12-frame ramp at 0.2-0.35 m/frame. The snap is
     decided per frame; the correction a body needs along its ray varies slowly.
  2. **id 40 at 384-396**: endzone-only frames before its sideline span; the endzone's ground point
     walks 2.6 m along x (its depth axis) in 12 frames, 13 m/s, then the sideline picks him up 0.7 m
     away. The endzone's depth noise, drawn as motion.
  3. **id 161 at 368-369**: the raw SIDELINE point hops 1.2 m when the ankle keypoints stop being
     confident and the box bottom takes over; at 375 an outlier box adds 1.6 m more.

Fixes measured on four rulers (live / whole-clip steps > 0.25 m/frame, root jitter, census, and the
drawn lower joints reprojected into the ENDZONE against its keypoints -- the sideline's depth axis is
that camera's lateral axis, so a slide along the ray shows there and nowhere else):

    baseline                       live 21   full 214   root p90 0.0294   census 2.00   endzone 8.8 / 15.2 px
    box anchored to ankles (3)     live 19   full 196   root p90 0.0286   census 1.94   endzone 8.8 / 15.2   ADOPTED
    temporal snap, median +-6 (1)  live 28   full 217   root p90 0.0289   census 1.96   endzone 8.9 / 16.3   REJECTED

The anchor (`play_timeline.anchor_boxes_to_ankles`): a box point takes the id's own median (ankle -
box) offset over its ankle frames within 15, with 3+ of them; 2462 box frames moved by p50 0.31 m
(exactly the box's known bias), p90 0.73. Better on every ruler, worse on none. The temporal-median
snap replaced every per-frame correction with a windowed median and filled unsnapped frames: the
piecewise medians step where the window's membership changes, and it moved bodies the per-frame
gates had rightly left alone. The veto-only variant -- keep every per-frame snap, drop the one more
than 1.0 m from the median of the same body's other snaps within +-6 frames (2+ of them), or alone
in its window and over 1.0 m -- was then measured on top of the anchor:

    anchor alone                   live 19   full 196 (1 over 0.6)   root p90 0.0286   census 1.94   endzone 8.9 / 15.1
    anchor + snap veto (1)         live 15   full 186 (0 over 0.6)   root p90 0.0278   census 1.94   endzone 8.9 / 15.1   ADOPTED

110 of 4635 snaps vetoed (2.4 %, the documented wrong-man share); the last step over 0.6 m in the
whole clip (id 76 at 637) goes with them. `depth_snap.veto_outlier_snaps`, VETO_WINDOW 6 / VETO_M 1.0.
One id pays: fragment 162 loses its lone snaps and its root jitter p90 goes 0.18 -> 0.44 (it was the
id the no-snap A/B had shown depends on the snap); the aggregates all improve, so it shipped.

The anchor's two knobs swept on the same four rulers (id 161's hop at 370 survived on one ankle
frame): w15 s2 = shipped; w15 s1 live 14 / full 188 / census 1.95; w30 s3 live 14 / full 182 / census
1.95 / endzone p90 15.3; w30 s1 live 13 / full 172 / root p90 0.0269 / census 1.96 / endzone p90 15.3.
Steps improve, both guards move the wrong way by a hair (+0.02 census, +0.2 px). Not adopted;
w15 s3 stays. CLOSED.

Mechanism 2, REJECTED: a Gaussian on x inside each id's endzone-only runs (sigma 4 and 8, 5869
frames touched) -- live 19 -> 19, full 196 -> 195, sigma 8 census 1.94 -> 1.97 and endzone p90 +0.3
px. The drift is a monotone 2.6 m ramp over 12 frames, which a smoother preserves by design; only a
velocity bound anchored at the sideline join could remove it, and it is two live steps on one id.

**Where the live play stands after all of it (07l, tag v44):** steps > 0.25 m/frame 15 (from 21;
none over 0.6 anywhere in the clip), root jitter p90 0.015, joint jitter p90 0.102 (from 0.229),
hinges 0 / 0, census 1.94. The largest remaining term is joint jitter on the ids whose fits are
garbage in stretches (162, 9, 4, 13, 17, 165 at 0.26-0.70) -- the case docs/PLAUSIBILITY.md reserves
for the local repair.

**08t to a fixpoint over the WHOLE clip (2026-09-15, 07l v44 -> v45).** Two things were wrong with
the first 08t pass: it reports one cut per id (the earliest), so the fragments it creates carry
switches of their own -- a dry run over the full clip found 25 more cuts, six of them INSIDE the live
play on first-pass fragments (165 @131, 167 @420, 169 @229, 173 @334, 161 @51, 175 @273) -- and it
was scoped to the live play on the argument that post-whistle hops are not worth fragmenting, while
four of the post-whistle switches were CROSS-TEAM tails (a KC id turning into a BAL man at 609, 615,
623, 566) drawn in the head's colour. Applied to a fixpoint (25 + 8 + 4 + 0 cuts, 3701 rows, 37 new
ids; 08v carried 378 fused + 203 sideline posed frames):

    v44 (live scope, one pass)   live 15   full 186   census live 1.94   root p90 0.0278
    v45 (whole clip, fixpoint)   live  9   full 150   census live 1.66   root p90 0.0265   joints unchanged

The pipeline's `switches` stage now loops 08t until a pass cuts nothing, over the whole clip
(CUT_TO_FRAME narrows it); END_LIVE is only 07l's window now. 08t and 08v back up with a counter
(`tracking.relabel.backup_path`) -- the second apply had overwritten the first pass's `.pre08t`, the
only copy before any cut, and a manual `.pre08t_full` snapshot saved it.
