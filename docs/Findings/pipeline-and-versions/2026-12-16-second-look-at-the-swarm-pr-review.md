---
type: findings
date: 2026-12-16
subject: pipeline-and-versions
---

# Second look at the swarm PR review: what to accept and reject

The review of pull requests 17 to 86 mostly holds. Two approvals are wrong (#61 crashes the live
pipeline, #21 breaks two scripts), three "changes" were fixed after it was written (#22, #26, #52),
and following its plan would lose the fix for a calibration loop that never ends.

## Tried

The owner's `REVIEW.md` (main at `f50d40e`). Gemini re-reviewed 7 of 9 areas in two runs; Claude
checked its rejections, the claims about #31 and the top issues, and, with Gemini's weekly quota
gone, some calibration and lens PRs, all by reading the code. Nothing was merged, closed or commented on, and nothing run on
footage.

## Reject

| Item | Why |
| --- | --- |
| #61 approve | `08c --from-cache` raises on repeated `(cam, frame, track_id)` rows. 08i writes them when it pairs overlapping continuations (up to 45 frames), so the identity stage would stop. Reproduced by a test; fixed on its branch in `9351e12` |
| #21 approve | `08y` and `09j` import `nfl_gsplat` before adding the repo to `sys.path`; run by hand under `smplx312` they fail. Fixed on its branch in `b6a4a51`, with a test |
| #22 changes | Fixed in `223871d`: old pose caches are checked by crop box. Decision 6 and the re-pose are moot |
| #26 changes | Fixed in `4ca3052`: frames outside the endzone clip are refused and left out |
| #52 changes | Fixed in `c495df4`: `--antialias` dropped |
| #33 close, with "drop `1dd93e3` from #31" | Together they lose the recursion fix. Reopen and merge #33 (it also raises), or keep the commit |
| Drop `94c66ad` from #31 | Only if #63 really merges after its play-1 A/B; otherwise the zero-padding bug stays |

## Accept

- **#31 changes.** True: the pipeline never passes the season to `08c` or `08n` (a 2025 game
  would read 2024 rosters), offence defaults to the coloured kit, and #48 and #63 are better than
  its own versions. Rebase it after the swarm PRs. It has since gained ten fixes the review never
  saw.
- **#32 changes, #50 close, #77 close if #36 merges.**
- **Approvals checked twice:** #17 to #20, #24, #25, #29, #34 to #46, #48, #49, #51, #54 to #60,
  #62 to #71, #73 to #76, #78; and by Claude's reading #23, #30, #53, #85, #86.
- **#72 and #83** add stages that run only with `SMOOTH_CAMERAS=1` or `JOINT_CAMERAS=1`.
- **Top issues:** `tl.members` clash (seen in #18 and #75), stale `keypoints_2d_ft2.parquet` under
  `--fresh` (fixed on #31), `test_settings` failing only from a second worktree.
- **Merge order,** with #33 put back.

## Minor defects found in approved PRs

Reported by Gemini; all four confirmed by a third review and fixed on their branches before merging
(#69 `22eadbb`, #71 `cfe45bd`, #76 `41a53b6`, #17 `6bf2cc8`).

- #69: with `prefilter=True` and a fractional level, the warp can sample black along the outer
  border (`field/footage_texture.py:187`).
- #71: `max_aniso` of 64 or more overflows an `int8` in `render/ground_plane.py:288` (default 16).
- #76: `05x_team_textures.py:221` never checks a film mask's size against the frame.
- #17: `05w_foot_contacts.py:71` gives a raw error when `cameras.npz` is missing.

## Not checked twice

Taken on the first review's word and green CI at first: #27, #28, #47, #79 to #82, #84, and top
issues 4 to 7. A third review (Sonnet agents, checked by Opus) then approved #27, #28, #47, #84 and
#79 to #82 by reading the code. #72 and #83 were checked only for being off by default. For the removals (#36 to
#43), a search also found no live reference to a deleted file.

## Decisions for the owner

Recommendations: #36 over #77; drop `--team-by-colour`, 08f and the `teams` stage together (the
render never passes the flag); #63 and #29 after their play-1 checks; game facts from #31's
`meta.yaml` with #39's checks and an `offence:` key; keep `05x` and `05z` until compared. The
licence questions (AGPL, CC BY-NC) are the owner's.

## Learned

A review of open pull requests goes stale within the hour: compare each verdict's time with the
branch's last commit.

## In the code today

All merged on 2026-12-16 except #29 and #63 (held for their play-1 checks): [the merge](2026-12-16-swarm-prs-merged.md).

## Related

- [Pipeline runs and versions](../pipeline-and-versions.md) · **Concepts:** [Identity](../../Concepts/identity.md), [Cameras](../../Concepts/cameras.md), [Render and viewer](../../Concepts/render-and-viewer.md)
