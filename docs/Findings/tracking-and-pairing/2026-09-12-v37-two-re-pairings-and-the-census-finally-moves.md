---
type: findings
date: 2026-09-12
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# V37: two re-pairings, and the census finally moves

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## v37: two re-pairings, and the census finally moves (2026-09-12)

`08s --give-up-incumbent` applied the two the gate passed, evicting each sitting endzone track to a
**fresh unused id rather than deleting it** (endzone 7 -> id 145, endzone 25 -> id 146; 648 track rows and
10676 keypoint rows moved). sideline 7 went from 95 to 467 endzone frames, sideline 25 from 172 to 181.

    05u, 2093 identical body-frames, 25 players    v36        v37
    id 25                                        0.69 m     0.02 m
    id  7                                        0.23       0.00
    every other player                           identical to the centimetre
    pooled |along-ray| p90                       0.22       0.05
    players worse by more than 0.10 m                       0 of 25

    05t per player (the same keypoints)      sideline p50/p90     endzone p50/p90
    id 7  v36                                    1.8 /  2.3        27.1 /  38.6
    id 7  v37                                    5.0 /  7.3         6.3 /   7.9
    id 25 v36                                   17.0 / 32.3        98.4 / 386.2
    id 25 v37                                    8.9 / 13.2        15.5 / 483.4

id 7 is the textbook case: near-perfect in the camera it was fitted to and 27 px in the other -- the
blind-camera signature -- replaced by 5-6 px in **both**, which is what a correct pairing looks like.

**The census moved for the first time this session: 3.02 -> 2.94 bodies a frame, and frames exactly
eleven-and-eleven 3 -> 9 of 361.** The mechanism is in the log rather than inferred: "frames beyond an
id's sideline span left out" fell **2110 -> 1412**, because a relabelled endzone track now sits under an
id with a long sideline span instead of being cut as out-of-span. Correct pairing buys population, not
just placement.

**The residual, named.** id 25 keeps the tail: its endzone p50 improves six-fold but p90 goes 386 -> 483
px, and it owns the pooled p99 rise (313.7 -> 388.5) while the metres stay flat (p99 1.01 -> 1.03, max
4.49 unchanged). That is time-localisation inside the new pairing -- right for most frames, badly wrong
on a minority -- and endzone 33 spans 378-562 against sideline 25's 381-634. The join should be per
interval, exactly as the earlier finding said.

**And time-localisation turns out NOT to be general, which makes that job small.** Scanning every
pairing's ray miss per 60-frame block (16 ids with 40+ paired ankle frames):

    id  frames  overall p50   best block   worst block   spread   over 0.6 m
    25      46        0.17         0.11          1.90     1.79       37 %     <- re-paired in v37
     7     184        0.08         0.03          1.54     1.51        7 %     <- re-paired in v37
    the other 14      0.04-0.19       --            --    0.02-0.10   0-2 %

Only **2 of 16** vary by more than 0.25 m between blocks, and they are precisely the two tracks v37
re-paired by eviction. Every long-standing pairing is flat. So the fix is not general interval support
in 08r/08s: it is trimming a newly applied relabel to the span where its rays actually agree, which is
a much smaller change than the earlier finding implied. The mechanism is plain enough -- an evicted
incumbent's replacement is chosen on the frames where both ids have confident ankles, and applied to the
whole span, so the edges of that span are where it goes wrong.
