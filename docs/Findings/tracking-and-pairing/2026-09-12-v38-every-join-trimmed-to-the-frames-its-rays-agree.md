---
type: findings
date: 2026-09-12
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# v38: every join trimmed to the frames its rays agree

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 1 of 2 of one long entry · [after](2026-09-12-the-deficit-is-recoverable-after-all-05u-scored-an-unchecked.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## v38: every join trimmed to the frames its rays agree, and it wins on all three rulers (2026-09-12)

08r now emits `frame_from`/`frame_to` -- the longest unbroken run whose ray miss is within
`--max-ray-miss` -- and 08s converts that by the clip offset and relabels only inside it, refusing a
proposal that carries no interval. v38 replays every join from the pre-pair backups rather than trimming
in place: six applied (0<-102, 7<-89, 11<-19, 25<-33, 28<-21, 80<-22), one eviction confined to its
interval (endzone 25 over 385-471 only, 51 track rows). Two-view coverage 25 -> **27 players**.

    05u, 2155 identical body-frames, 27 players    v37        v38
    id 25                                        0.23 m     0.04 m
    id 22                                        0.20       0.01
    every other player                           identical to the centimetre
    pooled |along-ray| p90 / p99              0.06 / 0.83   0.04 / 0.39
    players worse by more than 0.10 m                       0 of 27

    05t, 2299 paired body-frames                   v37        v38
    endzone p50 / p90 / p99               8.5/16.5/135.5   8.4/15.3/60.1
    endzone frames over  20 px              134 ( 5.8 %)    71 ( 3.1 %)
    endzone frames over  30 px               98 ( 4.3 %)    33 ( 1.4 %)
    endzone frames over 100 px               36 ( 1.6 %)    13 ( 0.6 %)
    sideline p50 / p90                        4.2 / 12.1    4.3 / 12.4

    census                                        2.94        2.84   (exactly 11 and 11: 9 -> 10)

The trim hits exactly what it was aimed at -- the tail. id 25's endzone p90 of 483 px is gone, and the
pooled p99 halves on both rulers while the sideline stays flat and no player regresses.

**And one result nobody proposed: id 22 improved from 0.20 m to 0.01 m without being a candidate.**
Endzone track 22 was relabelled onto sideline 80 only over frames 363-511; outside that window it keeps
its own id, and sideline 22 holds it there at 0.01 m. That single endzone track was covering **two
different men at different times**, and splitting it by interval gave each his own -- a failure whole-track
joining cannot even express, let alone repair.

**Scanned for more of them, and there are none.** Asking which sideline id wins each 60-frame block of
every endzone track flagged **19 of 25** -- which is not a finding, it is the same mistake as the
per-frame ray test, made again: no margin requirement, on a measurement where a neighbour at ~100 m
misses almost as little as the right man (10 confident joins out of 137 per-frame tests). Requiring the
block winner to beat its runner-up by 0.15 m and each claimant to hold two or more blocks leaves **1 of
19**, and that one does not survive inspection either: endzone 74 is claimed by sideline 74 over frames
440-559 at 0.08 m rays / 0.67 m turf, which is simply its own correct pairing, and by sideline 3 over
140-379 at 0.17 m rays but **1.42 m turf**, failing the 1.0 m cap outright. So the id 22 case was the
only real one, the interval trim already repaired it, and no further machinery is warranted.

**id 17, the worst remaining player (0.24 m along, 0.13 m across), is not a pairing problem either.**
Searched against every endzone track: the one in use is the best on both rulers (0.18 m rays, 0.71 m
turf), and every alternative is worse (0.25/0.70, 0.30/1.27, 0.80/1.93, 0.83/2.80, 1.19/6.11). A clean
negative -- stop looking for a partner there.

**So placement is done to diminishing returns and the census is the binding problem.** At pooled
|along-ray| p90 0.04 m and endzone p99 60 px, the remaining error is the body count at 2.84 a frame. The
measured cause at the snap is 21 ids for 22 players, KC 9 and BAL 12, because the sideline views the line
end-on and merges the offensive line into one mass -- while the endzone sees those men individually and
`endzone_only_ids` discards them as ghosts. The targeted fix looked like keeping an endzone-only id when NO
sideline body stands within ~1.5 m of it (2-4 such ids a frame, measured), which is the same "is the
sideline drawing that man" test `beyond_sideline_span` already carries.
