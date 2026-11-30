---
type: findings
date: 2026-09-25
subject: pipeline-and-versions
play: play 1 unless it says otherwise
---

# v117b to v122 and the deadline deliverables

Moved word for word. [Pipeline runs and versions](../pipeline-and-versions.md) · [untouched original](../../Archive/findings-2026-09/pipeline-and-versions.md)

## 2026-09-25 22:35 -- deadline push (user: a good product in ~9 h): v117b rendering; kits from the film; sky staged

**v117a** (live v116 tables + 5ba0160's placement code) rendered and strip-checked (review_v117a): Madubuike's lunge as
v116, the ball flight and catch right. Rulers = the measured combined arm.
**v117b** = v117a + the quarterback fold (port_v117b.sh: sideline track 54 under 80 at 548-569 -> 204; tables and caches
byte-identical to play_copy2 where it was measured: QB drift 1.2 m gone, sideline offset 6.0 -> 4.5 px, surges 15 -> 2,
07l identical) + the film's kits (fd99517: BAL white pants/socks, KC white cleats). 07l: steps 20 / 0, hops 0, census
live 0.04, planted 36 %; 09d jerk 2 (R arm), trunk 12 (Madubuike's real lunge). Viewer Version 32 (kits by region,
3f5f43a). Hi-fi render running (setup is slower now: anchor_feet's SMPL-X pass over every state).

**Measured and rejected tonight:** a per-man hole bias along the endzone ray ($S/patch_hole_bias.py: +-0.1 px, the
centre slightly worse); the depth snap refusing endzone points of sideline-tracked men missed on that frame
($S/patch_snap_notaken.py: census 0.04 -> 0.10 -- with Madubuike no longer snapped onto Ojabo's point, 12 Ravens at
575-586, so sideline track 45 late in the play may BE Ojabo); span_gap 45/60 (identical arms: Thuney's 595 cut is not the
beyond-span rule; his track ends by another rule, 0 frames of his 190 dropped there).
The centre's 35 px endzone offset is mostly the ruler: his endzone box is merged with the Raven he blocks and then
with Mahomes passing in front; on the film the drawn body is on #52.

**Staged:** render/sky.py (+ tests) -- a night-stadium backdrop split at the camera's own horizon; 05k --sky
($S/patch_repo_sky.py) to apply once no 05k process starts; then the v118 hi-fi = v117b + --sky.
**Write-up:** Version 19 drafted ($S/patch_doc_v19.py applied to the scratch page), publishes after v117b's film check.

## 2026-09-25 23:35 -- v117b = CURRENT BEST (film-checked); stadium backdrop in (05k --sky, viewer); v118 = v117b + sky rendering

**v117b film check:** sideline blend 536-552 -- in v116 the quarterback's body trails ~1 m to the left of Mahomes on the
footage, in v117b it sits on him. Kits on the run sheet match the film (Ravens all white). Write-up Version 19, viewer
Version 33 (kits by region + a stadium bowl under a night sky; checked once in Chrome).

**The stadium (render.sky, e8a1c82 / c66ea3c):** the black band over the far sideline was GROUND beyond the field
texture (the follow camera looks down; its horizon is above the frame), so a sky gradient did nothing. backdrop(K, R, t)
intersects each pixel's ray with the ground: turf within 7 m of the lines, a wall, then stands with a crowd hashed
per 0.55 m ground cell (fixed on the ground, no flicker) in red/white, fading; sky only for rays that point up.

**The late pile, measured again (not fixed):**
- Thuney's vanish at 601: timeline.MAX_GAP_FRAMES (30) is also the window in which a body is "anchored" against the
  duplicate rule; his sideline track ends at 565, so from 595 his endzone-placed body in the pile is deduped (a teammate
  within 0.9 m) and the hold ends at 601. MAX_GAP_FRAMES 45 keeps him (601-613) and #65 (342-344) but draws Raven 1
  beside Madubuike's body at 570-579 and drops him at 587-590: census 0.04 -> 0.08 (KC exactly 11.0, BAL 11.01 ->
  11.04). 60 adds a pre-snap KC ghost (164 at 265-276). Not adopted.
- Folding sideline track 45 (528-631, id 4) into id 1 (Ojabo) -- census 0.04 -> 0.43 (BAL 10.6): track 45 from 528 is
  NOT Ojabo; merging deletes a man. v117b's labels stand; id 4 is drawn on Ojabo's spot because the positional depth
  snap slides Madubuike's sideline ray onto Ojabo's endzone point, and refusing that snap (patch_snap_notaken) drew 12
  Ravens at 575-586 -- one more duplicate somewhere in that pile. Needs a frame-by-frame endzone-jersey pass.

## 2026-09-26 03:30 -- deadline deliverables: v122 published (showcase V5, write-up V20, Film Room V37)

**The product (all private claude.ai artifacts):** Showcase https://claude.ai/artifact/4ZvVyiVwGC99u35gs9P7j3 (Version 5:
the v122 follow camera 1080p, the skycam behind the offense 1080p, the render from the sideline broadcast camera's own
solved pose 720p -- render only, never footage); the Film Room viewer https://claude.ai/artifact/9mq5mktV21UEkAKd9Dq61m
(Version 37: v122 joints + the render's seated crowd in its stands); the write-up https://claude.ai/artifact/8Dz8YFmWYkvvHidyfJL9KM (Version 20). Local videos:
C:/Users/sumedh/diag/play_001_v122_hifi_1080.mp4, play_001_v122_skycam_1080.mp4, play_001_v122_sideline_view_720.mp4
(+ the local-only blend against the footage, play_001_v122_sideline_blend.mp4).

**Tonight, in order (all measured, the film the judge):** the late pile's identities (#98 one id, Thuney on the turf,
a ghost Raven gone; v119); lit bodies (render.shade, --shade); stands that rise with a seated crowd (render.sky bowl);
Madubuike's depth read off the film (film_reads.json + depth_snap.apply_depth_reads; v121); the spare-missed snap on
(Ojabo on #90, the RG drawn pre-snap; v122). Rulers v117b -> v122: census live 0.04 -> 0.00 (every frame snap to whistle
11 v 11), clip frames 11 v 11 373 -> 390 of 401, steps 20/0 and hops 0 unchanged, surges 4.8 % -> 4.3 %.
Rejected tonight: the short-box hidden-feet rule (census 0.16), folding track 69 into Ojabo (606-609 lose a Raven).

**Open, in order of what a viewer would notice:** after the whistle (602-615) the pile's depths are off again --
Madubuike steps round #74 (the endzone film reads "92" beside Ojabo at 612) while the read window ends at 596, #74's own
depth is off, and track 69 (Ojabo back in the sideline view, 606-642) draws a twelfth Raven at 610-615; the RG
flickers out at 342-344 pre-snap; two KC-12 frames at 215-216; poses in piles. The independent review of tonight's
code (render.shade, sky bowl, depth_snap, the loader hook) found no defects; its two notes are fixed in the docstring.

**Artifact video lesson:** videos published as plain files next to the page (the files map) sat on a loading spinner in
the viewer; the documented route is the artifact ASSET store -- declare capabilities {assets: {}}, upload with
asset: true (file_paths), and reference the returned "/_blob/<id>" URLs verbatim (Showcase Version 4-5; the poster
loads that way, the video's playback was not confirmed before the browser extension disconnected). The MP4s are also
remuxed +faststart now (moov first). Showcase V1 (00:06) probably never played its video either.

**Also tonight, outside this thread:** a separate agent built a one-play report from the tracks
(https://claude.ai/artifact/U3ddAQTQgcZzHUUvZGENGo; scripts in $S/play_report/, not in the repo).
