---
type: findings
date: 2026-09-13
subject: rulers
play: play 1 unless it says otherwise
---

# Where the play ends, and where play 1's body count stood

> **Corrected later:** the snap is not at frame 300, so 'live' numbers on 300-483 are mostly pre-snap. See [The snap was never at 300: the live window retracted, the crowd as ruler](../ball-and-play-events/2026-09-17-the-snap-was-never-at-300-the-live-window-retracted-the-crowd.md).

Moved word for word. [Rulers (how results are measured)](../rulers.md) · part 7 of 32 of one long entry · [before](../identity-and-teams/2026-09-13-the-run-surplus-second-pass-all-six-flagged-ids-are-real-men.md) · [after](../tracking-and-pairing/2026-09-14-merged-boxes-tiled-inference-ray-miss-and-the-wide-box-rule.md) · [untouched original](../../Archive/findings-2026-09/rulers.md)

**The end of the play is still unlocated, and the probe built to find it was broken (2026-09-13).** Two
proxies, both useless, recorded so nobody rebuilds them:

  - **Runner speed.** Taking the FASTEST Kansas City body per frame reports 48.0 m/s at frame 430, 35.6 at
    500 and 24.6 at 465. A world-class sprinter peaks near 12. A max over all bodies is dominated by
    whichever id is glitching, so "fastest KC >= 4 m/s across 300-560" says the metric is noise, not that
    the play is live. Any speed signal here needs ONE identified carrier and a median filter.
  - **Bodies beyond the sideline.** Zero anywhere in 300-560 -- but the crowd-crossing evidence recorded
    earlier in this document is at frames **580-620**, outside the window I scanned. The signal was real and
    I looked in the wrong place.

Eleventh instrument error of the session. What the run does show is genuine: drawn bodies climb from 20-21
at frames 300-335 (Kansas City 9, the snap deficit), to 23 at 345 as the pile separates, to **25-26 with
Kansas City at 13-14 across 390-430**. The surplus is concentrated exactly where the play is most congested,
which fits neither "aftermath crowd" nor any removal route -- all six flagged ids being real detected
players. The end of the play needs settling on the FOOTAGE, since eyes have been reliable tonight and
derived proxies have not.

**The play is LIVE through frame 470, so the window was right and the census thread closes here
(2026-09-13).** At frame 425 (24 bodies, KC 13, BAL 11) players are running and engaged in blocks with a
carrier in the scrum; at frame 470 (25 bodies, KC 12, BAL 13) a tackle is still forming, and the people at
the top of the plate are off-field on the sideline. No whistle, no converging officials, nobody standing
around. The aftermath explanation for the run surplus is therefore dead too, and 340-460 is all live play.

**Where that leaves play 1's body count.** Every removal route is closed -- the ghost rule, dedupe, cross-team
double-drawing, duplicates, officials, phantoms, and now the window itself. All six odd ids are real detected
players carrying wrong labels. The surplus is genuine over-counting during the congested phase, of which the
cluster test accounts for only ~0.2-0.5 bodies a frame (clusters 11.56 at 0.40 m and 11.29 at 0.50 m against
11.79 bodies); the remainder is unexplained. **Census stands at 1.98 a frame over the play, where the session
found it.**

One discrepancy recorded rather than acted on: at frame 425 the census reads KC 13 while a count of red
shirts on the plate gives roughly 10-11, with a dense knot of Kansas City dots over some 4-5 players in the
pile. That looks like more duplication than the cluster test measured. Eyeballing a pile is precisely what
produced several of this session's errors, so the instrument stands until a better one is built -- but the
disagreement is real and is the first thing to re-measure, with a method that can count bodies in a pile
without a radius.

**And the obvious candidate for that method does not work.** Pose skeletons look like a radius-free counter
-- one skeleton per person by construction -- but `keypoints_2d.parquet` is
`[frame, cam, global_player_id, joint, x, y, conf]` with exactly 17 joints per id and **no per-detection
key**. Each skeleton IS an id, so counting skeletons recounts the very ids the census counts and arbitrates
nothing. (Consistent at frame 425: 20 sideline skeletons against 24 drawn bodies, the difference being
endzone-only and interpolated states.) A genuinely independent count needs a FRESH pose inference over the
crop, ungated by tracking -- a GPU build rather than a query. Recorded so nobody spends an hour rediscovering
that the keypoints are id-keyed.
