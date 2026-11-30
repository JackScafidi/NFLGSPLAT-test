---
type: findings
date: 2026-09-08
subject: pipeline-and-versions
play: play 1 unless it says otherwise
---

# V23: the user's four notes on v22

Moved word for word. [Pipeline runs and versions](../pipeline-and-versions.md) · [untouched original](../../Archive/findings-2026-09/pipeline-and-versions.md)

## v23: the user's four notes on v22 (2026-09-08 evening)

The user, on v22: (1) jitter and shakiness, players glitching in and out;
(2) the QB the wrong colour, players near each other switched around;
(3) every build the same, linemen no bigger than corners; (4) which play
is this. Measured and answered:

**Glitching in and out** (ruler: a drawn id's runs between rendered
frames): 223 disappear/reappear events over 54 drawn ids, gaps of 4-16
frames, 781 vanished frames -- 293 with a ground point and dropped by the
dedupe, the rest interpolated through a short detection gap and then
dropped by the dedupe as the neighbour's copy (linemen 0.8 m apart). Fix
(`timeline._anchored_by_frame`): a state whose id the sideline detected
within MAX_GAP_FRAMES (30) of the frame is anchored, never a duplicate;
only ids unseen for longer dedupe.

**The QB** is sideline id 5 for the whole play (frames 14-628), kit votes
42 red / 2 white, team KC, drawn red throughout; what is wrong on him is
the NUMBER: the endzone track paired to him read 10 on 7 of 7 crops, and
#10 is Pacheco, who stands beside Mahomes in the shotgun -- the pairing
cannot tell two backfield players 1-2 m apart along the endzone's depth,
and the name follows the endzone's number. Open.

**Switched around**: the kit margin per detection flips for good inside
10 of 74 sideline tracks (sustained runs of the other kit, 20-135
confident detections): the linker handed the track to another player.
`tracking.split_by_kit` cuts a per-camera track where the smoothed kit
sign holds for >= 15 confident detections (a blip of 6 is a shadow); 30
cuts on play 1 (13 sideline, 17 endzone), stage `split` (08k) between
link and identity, so numbers, partners and avatars are per player.

**Builds**: every avatar had the regressor's near-neutral girth, only the
height from the roster. SMPL-X beta1 sets girth (+-27 % of mesh volume
per +-2) almost without touching stature; the neutral body is 77 kg at
1010 kg/m^3 (BMI 26), so a roster weight is a target mesh volume.
`roster_shape.betas_for_height_weight` meets both (Travis Jones 1.93 m /
152 kg -> beta1 +2.7, 150 kg; Marquise Brown 1.75 / 77 -> -0.3). All 21
named ids carry a weight; unnamed ids keep the default build.

**The play**: BAL @ KC, 2024 week 1 (the Thursday opener, 5 Sep 2024), KC
on offence, 2nd-and-20 from the Baltimore 24; the next clips in the
folder are KC 3rd-and-9 and 4th-and-9 from the 13, so the snap gained
11 yards. Named on it: Mahomes' track carries #10 (see above), Pacheco,
Noah Gray, JuJu Smith-Schuster, Humphrey, Taylor, Suamataia; BAL Stephens,
Cooper Jr., Ojabo, Travis Jones, Agholor.

v23 = the script from the link stage with the split stage, the anchored
dedupe and the weighted builds. Its chain: 30 cuts (151 -> 181 per-camera
tracks), OCR 41 of 181, 36 pairs (30 two-camera ids, 0 cross-kit, 10
paired a frame), 28 named (5 shared names demoted, the kicker vetoed), 24
players triangulated at 65 % / 7.8 px, refit 0.096 m, 3603 one-view
records at 3.6 px, 25 states a frame.

The anchoring alone over-corrects: a ruler of VISIBLE defects per pair of
rendered frames (a body vanishing with no body within 0.6 m of where it
was; two bodies within 0.4 m) on v23's caches -- v22's rule 155 vanishes /
108 doubles; anchoring alone 39 / 360 (a second fragment id interpolated
on top of its player's detected body is now kept); anchoring with the
rule that an interpolated state within INTERP_DUP_M of a detected one is
still a duplicate: 46 / 123 at 0.4 m, 55 / 121 at 0.5. Adopted 0.4. v23's
render carries the anchoring alone (360 doubles); v24 = v23 + the radius.

**Shakiness as rendered** (ruler: the timeline's interpolated poses at
the render stride through the FK, second differences per rendered step,
hands and feet): p50 38 mm, p90 267 mm on v23 -- fused and one-view
records alike, i.e. limbs jumping a quarter metre between rendered
frames at the p90, where a sprinting limb's true second difference is
a few cm; first differences (real motion) p50 36, p90 147. A zero-phase
moving average over the interpolated axis-angles (`timeline.
smooth_axis_angles`, POSE_SMOOTH_FRAMES source frames):

| window | jitter p50 / p90 (mm) | motion p50 / p90 (mm) | 2nd/1st |
|---|---|---|---|
| off | 38 / 267 | 36 / 147 | 1.08 |
| 5 | 21 / 150 | 33 / 140 | 0.65 |
| 9 | 15 / 95 | 29 / 119 | 0.50 |
| 15 | 10 / 65 | 24 / 94 | 0.41 |
| 21 | 7 / 50 | 20 / 81 | 0.35 |

Adopted 9 (0.15 s): the jitter halves at the p90 and 81 % of the p90
motion stays; past that the smoothing eats strides. v24 carries it.

v23 rendered 20:17 (`diag/play_001_v23_hifi_720.mp4`; stills against v22
in `diag/p1_v22_v23_strip.jpg`): the linemen are visibly bulkier and the
backs slimmer (the roster builds), 25 states a frame with the anchoring
alone (some doubles at fragment overlaps, as the ruler said). v24 = v23's
caches + the 0.4 m radius + the 9-frame pose filter, render only (21:04,
`diag/play_001_v24_hifi_720.mp4`, sent; stills against v22 in
`diag/p1_v22_v24_strip.jpg`): 24 bodies a frame, 28 named, 34 ids with a
roster weight, 366 tilt-clamped states (78 before the pose filter: the
average of neighbouring axis-angles leans a few bodies past the limit for
a frame; harmless, the clamp catches it). **v24 is the deliverable.** The
QB (sideline track 5, the lone back 5.5 m behind the line) is drawn red
throughout and carries #10 from the endzone's 7-of-7 reads; whether that
body is Mahomes with a misread 15 or Pacheco could not be settled from
the crops -- the user is asked.
