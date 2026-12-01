---
type: plan
date: 2026-11-30
status: superseded
---

# Motion, then play data: stages, each reviewed before it is built

**Superseded the same day by [the build stages](2026-11-30-foundations-build-stages.md).** Kept for
the baseline numbers, what was overturned and what was rejected.

The owner asked for stages that are justified, with the change and its
justification reviewed separately, built one at a time, motion first. Revised the same
day for [decision 0022](../../Decisions/0022-camera-data-decides.md): the camera data
decides; rules only weigh in.

**Baseline:** the joints the panopticpigskin.tech Film Room loads (play 1, 200
frames, 216 to 614, every second frame), measured on 2026-11-30. It is not this
repository's own run, and nothing here was checked on film. Every number is measured
again on our own play 1 before a gated stage starts.

**Rule:** a change must bring the body closer to the film than what it corrects, on
readings it was not given (a hidden camera, hidden frames or hand-marked feet).
Looking smoother or planted is not a reason to accept one. A keypoint is not the film
either: on a small blurred sprinter it can be wrong. The fine-tuned keypoints (`ft2`) were
trained mostly on this pipeline's own fits, so they cannot judge those fits.

## What overrides the cameras today

| Step | Effect | Class (0022) |
| --- | --- | --- |
| Running gait, 4.8 m/s and over (on by default) | Made-up legs, out of the film's phase. Sideline legs 9.9 to 17.8 px off when added. Leg joints over 25 px, with gait and lock against neither: endzone 323 to 298, sideline 114 to 76 | Replaced |
| Foot lock, 2.5 to 4.8 m/s (on with the gait) | Ankles 6.0 to 6.8 px off the keypoints; quarterback's endzone legs 56 to 67 | Replaced |
| Carry, throw, catch arms; the ball in those hands | Posed arms over the fit | Replaced where wrists are read |
| Quarterback before the snap | Held at one spot, 164 frames, in a posed stance | Inferred |
| Tackled man, held men, bridged gaps, median pose | Drawn where nobody is read | Inferred |
| Feet pinned to the turf (`placed_body`, every body) | No jump, dive or stride leaves the ground, even where two cameras read the height | Replaced with two cameras, inferred with one |
| Lean limited to 35 degrees (60 with two cameras) | Counted, not marked | Replaced |
| Flip, detour and box rules | Drop a pose a rule disagrees with | To become a weight (0023, choice 3) |
| Smoothing (half a second along the line of sight), joint limits | Readings averaged, however sure | Estimated |

Already off: holding set men (`FORMATION_STILL_M`), arm pumping, pose-prior shift, facing prior.

## Motion stages

### M1. A motion ruler with the film first (build second)

- **Change:** extend `scripts/09d_joint_rulers.py`: first the distance to the keypoints
  in each camera and to any hidden ones; then foot speed and planted share by
  hip-speed band, stillness before the snap, hip surges (over 25 m/s²) and turns. Every
  row is split by D4's labels.
- **Justification:** the baseline table's "planted 36 %" over 6 m/s is the made-up gait,
  scored as good. A ruler that rewards invention cannot judge a reconstruction.
- **Review of the change:** reads files, alters no body. Must reproduce known values on a
  synthetic case first. Needs D4, or it cannot tell data from invention.
- **Review of the justification:** strong. Every later stage is accepted or refused by it.
- **Verdict: build, after D4.**

| Hip speed, m/s | Share of samples | Slower ankle / hips | Planted | Legs from |
| --- | --- | --- | --- | --- |
| 0.3 to 1 | 11 % | 1.41 | 7 % | fit |
| 1 to 2.5 | 29 % | 0.80 | 9 % | fit |
| 2.5 to 4.8 | 41 % | 0.72 | 21 % | fit, part locked |
| 4.8 to 6 | 8 % | 0.67 | 18 % | gait |
| 6 and over | 9 % | 0.52 | 36 % | gait |

### M2. Set men as evidence, never frozen (gated: our play 1)

- **Change:** (a) use the set second to measure how far each man's reading wanders, per
  camera and per kind (ankle, box, fit, one camera or two). That turns the confidence of a
  reading into a number. (b) Replace the plain average of the cameras with one weighed by
  those numbers. "Set" adds a weak, finite pull toward standing still: a confident
  reading of movement wins, an unsure one leans on his own confident frames.
- **Justification:** `ground_positions` averages the cameras equally and stores no
  uncertainty. In the baseline (334 to 378) five of nine set Chiefs vary 0.3 to 3.7 cm,
  while Thuney, Humphrey, Gray and the quarterback vary 5 to 16 cm. Their shared movement
  is only 2 to 3 cm, and subtracting it helped nobody much: the error is each man's own
  reading, not the camera drifting.
- **Review of the change:** (a) alters nothing. (b) touches every position, so it
  runs against the present one on hidden confident readings and must predict them
  better. Real weight shifts must survive: tested on synthetic movement. It needs no
  exact snap, because confident readings release it.
- **Review of the justification:** the five still men may be held or bridged rather than
  read; the export cannot say. (a) must use measured frames only, so D4 comes first. The
  quarterback is a hold here and proves nothing.
- **Verdict: build (a) after play 1 runs, (b) only if (a) finds errors that differ.**

### M3. Feet from better readings, no lock (gated, in steps)

- **Change:** (a) find where the foot is lost: the keypoint, fitting every second frame, the fit,
  the smoothing, or the hips sliding. (b) Then fix only that: hips first if they slide;
  larger crops of each man, heel and toe points, every frame fitted, or both cameras.
- **Justification:** joggers' legs follow their keypoints (6 px, correlation 0.85 to 0.99)
  yet the foot slides, so the fit is not the cause there. A foot cannot stand
  still under hips that slide, and hips surge across the field (17 % of live frames before
  a placement fix, 6 % after), more where one camera sees the man. (That fix also took
  planted feet from 14 to 37 %, but with the gait's legs, so it proves nothing on read feet.)
- **Review of the change:** (a) alters nothing and needs about 20 hand-marked foot
  contacts as truth. Detection runs on the whole frame; larger crops for keypoints look
  untried. (Tiling the frame for *detection* was rejected.)
- **Review of the justification:** strong for joggers, weak for sprinters, whose ankles
  may be unreadable at 60 frames a second. Then we say so and mark them.
- **Verdict: build (a) after play 1 runs; (b) on its result.**

### M4. Take the replacements out (gated: D4, M1)

- **Change:** the data and the 3D view use the read legs and arms. Gait, lock and posed
  arms become an option, off.
- **Justification:** decision 0022; the table above.
- **Review of the change:** `GAIT=0` exists and switches both. The arms need a switch. Feet
  will slide and runners look crouched until M3. Posed arms stay only where the wrists are
  unread, marked inferred.
- **Review of the justification:** strong. The old finding to keep the gait was about how
  the render looked; both versions still get film strips for play 1.
- **Verdict: build after M1, so the change is measured.**

### M5. Four fast turns (film check, no change)

- The quarterback 538 to 548, Ojabo 544 to 550, Oweh 574 to 584 and Humphrey 576 to 582:
  120 to 186 degrees in a third of a second. Look on both films. Four events do not
  justify a rule.

### M6. Through a pile from both ends (the owner's idea; gated: M2(a))

- Follow each man forwards into a pile and backwards from where he is next clear, and join
  the two. Change, review and test: [0023, choice 2](../../Decisions/0023-data-foundations.md).

## Play data stages

### D4. Say where every joint came from (build first)

- **Change:** keep the body as read beside the body as drawn, and export per man and frame:
  measured, estimated, inferred or replaced, the reason, which cameras saw him, and how far
  each joint was moved.
- **Justification:** decision 0022 cannot be followed or checked without it. Today the
  export cannot tell a read foot from an invented one.
- **Review of the change:** additive; no pose changes. Comparing before and after each step
  needs no edit to the gait, lock or arm code, and catches steps nobody listed.
- **Review of the justification:** strong; M1, M2 and M4 depend on it.
- **Verdict: build first.**

### D1. Names that begin with P, and number 0 (build in two parts)

- **Change:** (a) one helper that knows a placeholder is `P` followed by digits, used where
  names are exported and drawn; and show number 0. (b) The same in
  `identity/exclusive.py`, `identity/roles.py` and the 08c counts.
- **Justification:** `startswith("P")` treats **Patrick Mahomes as unnamed**; `jersey > 0`
  drops Roquan Smith's 0.
- **Review of the change:** (a) only labels. (b) can move placement, so it waits.
- **Review of the justification:** read in the code, and the export shows both.
- **Verdict: (a) now; (b) after the baseline, measured.**

### D2. One table of events (build now)

- **Change:** snap, release, catch, down and end, each with its source: film, typed by hand
  or worked out. The retracted `los.snap` (300) is not used as a snap.
- **Review of the change:** additive. `08n` is left alone: its window finds the same
  formation.
- **Review of the justification:** proven. The exact snap (388 to 396) needs the film.
- **Verdict: build.**

### D3. The ball only where it was read (build now)

- **Change:** export the ball with its label, and not at all where it holds a default. Today
  odd frames carry 1.10 m. Never put it in the hands to fill a gap.
- **Review of the change:** no drawn frame changes; `gaze.look_table` reads the ball, so
  compare its output.
- **Review of the justification:** certain, invisible in the render, matters for data.
- **Verdict: build.**

### D5. Unread players by elimination (gated)

- **Change:** offer candidates for unread men from the league's list of 22, marked
  inferred, never written as a read name.
- **Review:** two similar receivers may stay ambiguous: name neither. 2024 lists exist.
- **Verdict: after play 1 runs.**

### D6 and D7. The ball's path from both films (experiment)

- **Change:** one path fitted to ball detections in both cameras, including the snap
  exchange (49 m/s at 396 today). Physics only weighs between detections.
- **Review:** a film reader once fed a junk flight (v76). It refuses where detections are few.
- **Verdict: after two plays.**

## Rejected

- Holding set men; locking slow feet; a foot-contact model that moves feet (0022).
- Retuning the gait or lock; smoothing away sidesteps, overlaps, jitter or turns.
- Moving the camera to still the set men: their shared movement is 2 to 3 cm.

## Order

D4, M1, D1(a), D2, D3: no footage needed. Then M4 and play 1 on the PC, measured both
ways. Then M2(a), M3(a), M5, D1(b), D5; then M2(b), M3(b), M6, D6, D7 on their results.

## Related

- **Concepts:** [Feet](../../Concepts/feet.md), [Placement](../../Concepts/placement.md), [Ball](../../Concepts/ball.md), [Play data](../../Concepts/play-data.md)
- **Findings:** [gait against lock](../../Findings/pose/2026-09-25-vposer-shift-rejected-05rs-merged-box-rule-fixed-v116.md), [surges and the gait's film check](../../Findings/pipeline-and-versions/2026-09-25-v116-two-placement-fixes-measured-and-the-pause.md), [the gait's cost](../../Findings/motion/2026-09-17-a-gait-for-the-legs-and-v51.md), [joggers](../../Findings/motion/2026-09-23-the-jogging-band-and-the-foot-locks-first-arm.md)
