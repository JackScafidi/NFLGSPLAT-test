---
type: findings
date: 2026-09-21
subject: tracking-and-pairing
play: play 1 unless it says otherwise
---

# v92 and v93: the film-true ids ported

Moved word for word. [Tracking and pairing](../tracking-and-pairing.md) · part 1 of 5 of one long entry · [after](2026-09-22-kansas-citys-surplus-on-v93-man-b-was-man-a.md) · [untouched original](../../Archive/findings-2026-09/tracking-and-pairing.md)

## 2026-09-21 21:40 -- v92: the film-true ids, measured first on a scratch copy, then ported (render launched)

With the hole chain in place (879e8fe) the film-true assignment that lost at 20:00 wins. Measured on the scratch copy
first (`$S/play_copy`, 2.6 GB): 0.826 -> 0.629 (chain) -> 0.545 (Ojabo one id) -> 0.451 (id 40 emptied); then the same
eleven operations on the live tables: **steps 2 / hops 0 / census 0.441** (v91: 0.465), Ojabo's 173-frame vanish gone.
- **id 1 = David Ojabo (90)**: his own sideline track to 413 (the fragment boxes 414-420 dropped), id 40's sideline
  track 40 (405-526) and sideline track-45 rows 485-527, the endzone track 40 to 416 (it wore 90), and the endzone-only
  112 (524-634, the 90 vote) -- drawn 395-565, 572-575, 595-605.
- **id 4 = Nnamdi Madubuike (92)**: as before plus the sideline track-45 rows 528-660 and endzone track 45 (539-577) that
  were id 40's, and 212 -- drawn 395-493, 520-609; his 494-519 (down beside 65, no box in either camera) remains.
- **id 7 = Malik Harrison (40)**: his own tracks all along; id 40's endzone rows 417-538 (they wore 40) were his second
  copy and are dropped. **id 40 no longer exists.** The twelfth Raven at 414-434 was Ojabo drawn twice (id 1 held at his
  fragment spot while the sideline already boxed him as 40).
- Recipe that worked: play the fold sequence on a copy of the play dir (08z/08za take --play-dir), read the loader's
  rulers there, then port. Remaining: 157 (KC man B) 501-546, 4 494-519, 171 600-607 (Roquan under the pile), 139.

**v92 rendered (2026-09-22 00:35, after a GPU pause for the user's own tests): `diag/play_001_v92_hifi_720.mp4` +
`_sideline_blend` / `_sideline_sbs` / `_endzone_blend`. CURRENT BEST, film-checked.** 07l on 395-607: live steps 2, hops
0, census 0.44 (KC 11.12 / BAL 10.89). The pile checked at 420-570 (`diag/pocket/pile_v92_check.png`): two bodies drawn
beside KC 65 and the right tackle where the film shows one man visible and one hidden behind him, the left pile
(98, 99, the nose tackle) matches, Ojabo one body from the snap. Tables `*.v92`; the Film Room republished on v92
(Version 6). Next patch, drafted in `$S/patch_uncovered.py`: the static hold ends only after STAND_UNCOVERED_FRAMES
(3) consecutive uncovered frames (id 4 dies at 494 on a detector dropout of the covering box).

**2026-09-22 00:55 -- the hold's cover-dropout tolerance (STAND_UNCOVERED_FRAMES), v93 launched.** The static hold ended on
the first frame the last box stood uncovered; id 4's covering boxes come and go at 494-499 (a detector dropout, he is on
the turf beside 65 on the film) and the hold died there. Ending only after N consecutive uncovered frames, A/B through the
loader on 395-607: N=1 census 0.441, N=3 0.413, N=6 0.305 (id 4 drawn 395-609 continuous; steps 2 / hops 0 in every arm).
6 adopted; a man who really left costs at most six held frames at his last spot. v93 = the v92 tables + this constant;
render launched 00:55, tables snapshotted `*.v93`. Remaining vanishings on the play window: 157 (KC man B, 501-546),
171 (Roquan under the tackle pile 600-607), 139 (601-604).

**v93 rendered (2026-09-22 ~06:00): `diag/play_001_v93_hifi_720.mp4` + `_sideline_blend` / `_sideline_sbs` / `_endzone_blend`.
CURRENT BEST, film-checked.** 07l on 395-607: live steps 2, hops 0, census 0.31 (KC 11.15 / BAL 11.02). Film check at
490-540 (`diag/pocket/pile_v93_check.png`): id 4 held beside KC 65 through his turf frames where the film has him hidden
behind 65, nothing else moved from v92. Tables `*.v93` (= v92's), the Film Room on v93 (Version 7). Remaining
vanishings on the play window: 157 (KC man B 501-546: his row at 500 sits on Thuney's spot, so a hold there would be a
twin), 171 (Roquan under the tackle pile 600-607), 139 (601-604). A "successor must be newborn" rule for the hold was
tried and left OFF: it disarms the box-twin protection (unit test: id 40 held 20 frames on 198's spot). The film-true
scratch copy (`$S/play_copy`) deleted after porting.
