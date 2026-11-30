---
type: findings
date: 2026-09-12
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# The deficit is recoverable after all; 05u scored an unchecked truth

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 2 of 2 of one long entry · [before](2026-09-12-v38-every-join-trimmed-to-the-frames-its-rays-agree.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

**Measured before building it, and it is dead.** Counting endzone bodies with no sideline body within
1.5 m, by phase:

    snap (300-340)       3.5 a frame     KC 0.2     BAL 3.4
    run  (340-460)       3.0             KC 0.3     BAL 2.8
    after the whistle    5.0             KC 2.1     BAL 3.0
    late (560-660)      16.3             KC 9.9     BAL 6.4

At the snap they are almost entirely Baltimore and essentially **zero Kansas City** -- and KC is the team
short by two, while BAL is already over at twelve. The rule would add bodies to the wrong team. The ids
most often "alone" are 85 and 87 at 510 frames each, which are the officials the behind-the-offence rule
already excludes, plus 88 and 106 from the same list.

The reason is structural: **in a pile every occluded man has a sideline body within 1.5 m by
construction -- his neighbour.** So "no sideline body nearby" cannot tell a man the sideline merged into
his neighbour from a man it already draws, which was the entire point. Recovering the line needs the
endzone bodies admitted with a correct identity, and that is the pairing problem again -- which needs
both cameras to see the ankles, exactly what a pile denies. Do not re-propose a proximity test here.

**But the deficit IS recoverable, and I nearly concluded otherwise on a bad number.** In the line box
(|x - LOS| <= 3 m, |y| <= 8 m) the endzone resolves **9-11 Kansas City ground points** on every sampled
frame from 290 to 360, against the sideline's 7-8 and the 6-7 the render actually draws. Pooling the two
cameras' points at 0.6 m then gave KC **12-13 places**, which is more men than can be in that box, and I
read that as the endzone over-segmenting the pile -- which would have killed the whole line of attack.
It is a clustering artifact: a man whose sideline and endzone points sit more than 0.6 m apart is
counted twice by the pooling, so the pooled figure inflates and means nothing here.

The film settles it. Marking the endzone's line-box ground points on frame 285 (= sideline 300) gives
**10 markers and exactly 10 distinct red-jerseyed men** -- 87, 76, 62, 15, 65, 7, 83, 12, 10 and one
half-hidden behind 87 -- each marker at a different man's feet, none stacked on one body. The endzone
genuinely resolves the men the sideline merges into a mass.

So the route is admission by **region and count, not identity**: inside the line box, where the endzone
resolves more distinct places than the sideline, the surplus are real men. That needs no pairing, which
is what the pile denies. The risk is drawing a body at the wrong depth, so it must be scored on 05t and
05u as well as the census. That was the next build, and it is dead too -- measured before writing it.

The candidates do not separate from the duplicates by distance. Splitting every Kansas City endzone body
in the line box by whether the sideline tracks that id **anywhere** (so the sideline can see him: a
re-count) or **never** (so it cannot: plausibly a man it merged), and measuring how far each sits from
the nearest sideline KC body:

    the sideline DOES track this id elsewhere (a re-count)   1150 body-frames   p50 1.16 m
    the sideline NEVER tracks this id (plausibly unseen)      579 body-frames   p50 1.17 m

    threshold   admits unseen   admits re-counts   purity
      0.6 m          436              873           33 %
      1.0            301              654           32 %
      1.2            287              531           35 %
      1.5            216              149           59 %
      2.0             82              101           45 %

Identical medians, and no threshold reaches even 60 % purity; the 1.5 m bump sits between 35 % and 45 %,
so it is a wiggle in a noisy curve, not a boundary. Tuning to it would be fitting noise.

The film had already shown why, on the snap frame: of the four candidates there, id 37 sits at lineman
76's feet with the sideline's own point 0.68 m away and id 22 sits on the back 10 with sideline points
beneath it -- both re-counts -- while id 38 and id 74 stand on men carrying no sideline point at all. Two
real and two duplicates, at 1.38/1.49 m and 0.68/1.06 m, ranges that overlap the moment cross-camera
disagreement is included. **A man the sideline merged into his neighbour and a man it already draws sit
the same distance from that neighbour.** Proximity cannot tell them apart, in the line box or anywhere
else.

So the census route through geometry is closed: admitting the line needs identity for those bodies, and
the pile is exactly what denies identity (both cameras must see the ankles). The remaining honest
options are a detector that separates overlapping bodies in the sideline view, or accepting that the
snap deficit is not recoverable from this footage.

**Jersey identity cannot admit them either.** The obvious next door: the endzone plainly shows the
linemen's numbers, the OCR reads them confidently (id 86 reads 62 on 250 frames, id 97 reads 82 on 215,
id 38 reads 55 on 326), so a body with a number is a man whether or not the ankle rays can pair him.
Dead, because `player_uid` is **not unique per man**: seven uids are claimed by two or three different ids
(`2024_T1_7` by ids 22, 76 and 80; `2024_T1_62` by 33, 139 and 140; `2024_T1_52` by 17 and 104), three
ids carry more than one uid (id 25 reads 76 on 112 frames, 62 on 87, 5 on 9), and the totals are 16 and
16 against a truth of 11 and 11. Admitting a body because it carries a number would draw the same man two
or three times -- the ghost problem in a new costume.

**Two corrections to myself, both from reading rather than assuming.** I reported the line-box candidates
as having "no identity" because `PlayerIdentity.name` was None: that attribute does not exist on the
object at all (`cameras, corroborated, height_m, jersey, player, team, total_votes, tracks, votes,
weight_lb`), and the identities are populated -- the sample resolves to jersey 21, BAL, "Brandon
Stephens". And I reported that `pipeline_play.sh` would reproduce roughly v34 because it runs 05p without
`--two-view`: it does not, line 59 sets `--two-view --endzone-weight $EZW` unless `ONE_VIEW=1`, and
`TWO_VIEW_PX_MAX = 40` is already the committed default inside 05p. The real gap was narrower -- 08r/08s
were not pipeline stages, so a fresh play got v38's fitting but not its pairing. Now wired in as `pair`,
between `twins` and `roles`, because 08s rewrites the tables that roles/tri/refit all read.

**The single worst body-frame in the play is id 17 at frames 458-460**, 4.49 m along the ray -- and the
two cameras' ankle rays there miss by **2.34 m**, so the triangulated "truth" is itself wrong. It is a
mis-paired window, not a misplaced body, and it accounts for id 17's 0.13 m across-ray component, the
last named placement defect. A candidate for the same interval trim.

**So 05u was scoring bodies against a truth it had never checked, and the fix moves the headline.** The
ruler now drops any frame whose two cameras' ankle rays miss by more than 0.6 m -- the same bound the
two-view fit uses to call a frame mis-paired -- because a crossing point the cameras disagree about is
not a truth to score against. On play 1 that is **15 body-frames of 2161**, and the effect is entirely
in the tail:

    pooled |along-ray|        v37 before -> after     v38 before -> after
    p99                        0.83 -> 0.70 m          0.39 -> 0.36 m
    max                        4.49 -> 1.50            4.49 -> 0.62

Every player's median is unchanged and it is still 0 of 27 worse, which is the signature of removing
noise rather than data. **The worst body-frame in play 1 is 0.62 m, not 4.49 m** -- the figure quoted in
the v36, v37 and v38 entries above was the mis-paired id 17 window being scored as placement error.

The general lesson, which cost three entries' worth of inflated maxima: a ruler that scores against a
triangulated point must validate the triangulation first. The same discipline as the cross-view ruler
itself -- measure with an instrument whose own error you have bounded.
