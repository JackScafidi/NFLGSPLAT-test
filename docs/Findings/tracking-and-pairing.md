---
type: findings
topic: tracking-and-pairing
notes: 37
---

# Tracking and pairing

Detections, tracks, and which sideline track and endzone track are the same person: pairing, folding two IDs into one, and splitting one ID that holds two people.

Open the one note you need. "(corrected)" notes start with what was withdrawn and
where. Word counts are of the original text.

**Concepts:** [Tracking](../Concepts/tracking.md), [Identity](../Concepts/identity.md), [Placement](../Concepts/placement.md), [Census](../Concepts/census.md), [Footage review](../Concepts/footage-review.md)
**Decisions:** [0005: Don't merge twin tracks by box geometry](../Decisions/0005-dont-merge-twin-tracks-by-box-geometry.md), [0006: Don't pair cameras by the regressor's body pose](../Decisions/0006-regressor-pose-is-not-a-pairing-cue.md)


**Before trying something:** [what was tried and did not work](tracking-and-pairing/tracking-and-pairing-did-not-work.md)

| Date | Note | Words |
| --- | --- | --- |
| 2026-09-07 | [One avatar per sideline track; the pairing stays ambiguous](tracking-and-pairing/2026-09-07-one-avatar-per-sideline-track-the-pairing-stays-ambiguous.md) | 337 |
| 2026-09-08 | [V21: a wrong pair sawtoothed by a metre a frame](tracking-and-pairing/2026-09-08-v21-a-wrong-pair-sawtoothed-by-a-metre-a-frame.md) | 481 |
| 2026-09-10 | [The cameras' ankle RAYS, not their ground points, say whether a pair is right](tracking-and-pairing/2026-09-10-the-cameras-ankle-rays-not-their-ground-points-say-whether-a.md) | 307 |
| 2026-09-10 | [Two ids on one body: the feet tell, the boxes do not](tracking-and-pairing/2026-09-10-two-ids-on-one-body-the-feet-tell-the-boxes-do-not.md) | 364 |
| 2026-09-11 | [V34: the gap fill lands, and the count turns out to be fragmentation](tracking-and-pairing/2026-09-11-v34-the-gap-fill-lands-and-the-count-turns-out-to-be.md) | 247 |
| 2026-09-12 | [Four of six are re-pairings; two of the generator's rules were wrong](tracking-and-pairing/2026-09-12-four-of-six-are-re-pairings-two-of-the-generators-rules-were.md) | 825 |
| 2026-09-12 | [Fragmentation is the wrong word: a cross-camera bookkeeping failure](tracking-and-pairing/2026-09-12-fragmentation-is-the-wrong-word-a-cross-camera-bookkeeping.md) | 913 |
| 2026-09-12 | [How far each endzone-only id's nearest sideline body is](tracking-and-pairing/2026-09-12-how-far-each-endzone-only-ids-nearest-sideline-body-is.md) | 929 |
| 2026-09-12 | [The deficit is recoverable after all; 05u scored an unchecked truth](tracking-and-pairing/2026-09-12-the-deficit-is-recoverable-after-all-05u-scored-an-unchecked.md) | 1376 |
| 2026-09-12 | [V36: the four pairings applied, and they pay in metres](tracking-and-pairing/2026-09-12-v36-the-four-pairings-applied-and-they-pay-in-metres.md) | 432 |
| 2026-09-12 | [V37: two re-pairings, and the census finally moves](tracking-and-pairing/2026-09-12-v37-two-re-pairings-and-the-census-finally-moves.md) | 519 |
| 2026-09-12 | [v38: every join trimmed to the frames its rays agree](tracking-and-pairing/2026-09-12-v38-every-join-trimmed-to-the-frames-its-rays-agree.md) | 682 |
| 2026-09-13 | [Snap deficit: the ghost rule and dedupe measured and rejected](tracking-and-pairing/2026-09-13-snap-deficit-the-ghost-rule-and-dedupe-measured-and-rejected.md) (corrected) | 700 |
| 2026-09-13 | [The dedupe fix: half shipped, half reverted, then closed on two plays](tracking-and-pairing/2026-09-13-the-dedupe-fix-half-shipped-half-reverted-then-closed-on-two.md) | 926 |
| 2026-09-13 | [The snap deficit is recoverable, but the principled gate is rejected](tracking-and-pairing/2026-09-13-the-snap-deficit-is-recoverable-but-the-principled-gate-is.md) (corrected) | 709 |
| 2026-09-14 | [Merged boxes: tiled inference, ray miss and the wide-box rule](tracking-and-pairing/2026-09-14-merged-boxes-tiled-inference-ray-miss-and-the-wide-box-rule.md) | 1064 |
| 2026-09-15 | [Pairing by formation position is what 08r does](tracking-and-pairing/2026-09-15-pairing-by-formation-position-is-what-08r-does.md) | 145 |
| 2026-09-16 | [Twins on the live play, and ids that start mid-play](tracking-and-pairing/2026-09-16-twins-on-the-live-play-and-ids-that-start-mid-play.md) | 650 |
| 2026-09-17 | [Box twins, an official drawn as a Raven, and the despike (v56, v57)](tracking-and-pairing/2026-09-17-box-twins-an-official-drawn-as-a-raven-and-the-despike-v56-v57.md) | 973 |
| 2026-09-18 | [Guessed teams on short fragments, and the men missing before the snap (v60)](tracking-and-pairing/2026-09-18-guessed-teams-on-short-fragments-and-the-men-missing-before.md) | 1046 |
| 2026-09-18 | [The quarterback is five ids, and none of them covers the snap](tracking-and-pairing/2026-09-18-the-quarterback-is-five-ids-and-none-of-them-covers-the-snap.md) | 670 |
| 2026-09-19 | [The Baltimore deficit on the film; pocket vouch and centre fold rejected](tracking-and-pairing/2026-09-19-the-baltimore-deficit-on-the-film-pocket-vouch-and-centre-fold.md) | 773 |
| 2026-09-19 | [v80 rejected; the twin-stretch rule asks both cameras (v81)](tracking-and-pairing/2026-09-19-v80-rejected-the-twin-stretch-rule-asks-both-cameras-v81.md) | 538 |
| 2026-09-20 | [A white ghost on the centre: the nose tackle's second id: and the lock's gate made honest (v87)](tracking-and-pairing/2026-09-20-a-white-ghost-on-the-centre-the-nose-tackles-second-id-and-the.md) | 580 |
| 2026-09-20 | [The KC 12th man on the right of the line: three ids on two men, folded on the film (v86)](tracking-and-pairing/2026-09-20-the-kc-12th-man-on-the-right-of-the-line-three-ids-on-two-men.md) | 860 |
| 2026-09-21 | [The left of the KC line: two men, four crossed ids, and a fold per camera (v89)](tracking-and-pairing/2026-09-21-the-left-of-the-kc-line-two-men-four-crossed-ids-and-a-fold.md) | 561 |
| 2026-09-21 | [The Ravens' count: every candidate for the eleventh man, checked and named](tracking-and-pairing/2026-09-21-the-ravens-count-every-candidate-for-the-eleventh-man-checked.md) | 394 |
| 2026-09-21 | [The two missing Ravens after 434 were in the tables (v90 in progress)](tracking-and-pairing/2026-09-21-the-two-missing-ravens-after-434-were-in-the-tables-v90-in.md) | 1491 |
| 2026-09-21 | [v92 and v93: the film-true ids ported](tracking-and-pairing/2026-09-21-v92-and-v93-the-film-true-ids-ported.md) | 662 |
| 2026-09-22 | [Kansas City's surplus on v93: man B was man A](tracking-and-pairing/2026-09-22-kansas-citys-surplus-on-v93-man-b-was-man-a.md) | 556 |
| 2026-09-22 | [Not a merge but an id swap at 557 (v94, v95)](tracking-and-pairing/2026-09-22-not-a-merge-but-an-id-swap-at-557-v94-v95.md) | 605 |
| 2026-09-22 | [The centre's tail is a merged box, and it moves the quarterback](tracking-and-pairing/2026-09-22-the-centres-tail-is-a-merged-box-and-it-moves-the-quarterback.md) | 983 |
| 2026-09-22 | [The pre-snap stretch and the Kansas City line, measured on v95](tracking-and-pairing/2026-09-22-the-pre-snap-stretch-and-the-kansas-city-line-measured-on-v95.md) | 807 |
| 2026-09-25 | [The KC left line untangled on the copy (chain 2 measured; chain 3 = the port candidate, running)](tracking-and-pairing/2026-09-25-the-kc-left-line-untangled-on-the-copy-chain-2-measured-chain.md) (corrected) | 356 |
| 2026-09-25 | [The pre-snap KC line + quarterback fold PORTED (v113 tables); endzone regressor poses (flag)](tracking-and-pairing/2026-09-25-the-pre-snap-kc-line-quarterback-fold-ported-v113-tables.md) | 301 |
| 2026-09-25 | [The pre-snap line answered on the film; a dead pre-snap fill found; the hole chain's outlier](tracking-and-pairing/2026-09-25-the-pre-snap-line-answered-on-the-film-a-dead-pre-snap-fill.md) | 581 |
| 2026-09-26 | [The late pile read on the film (v119 tables): #98 one id, Thuney on the ground, a ghost Raven gone](tracking-and-pairing/2026-09-26-the-late-pile-read-on-the-film-v119-tables-98-one-id-thuney-on.md) | 693 |
