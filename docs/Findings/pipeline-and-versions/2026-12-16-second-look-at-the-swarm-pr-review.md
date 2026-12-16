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

The owner's `REVIEW.md` (main at `f50d40e`). Gemini re-reviewed 3 of 9 areas (pipeline, identity,
render) before its quota ran out; Claude checked its rejections and the claims about #31 and the
top issues by reading the code. Nothing was merged, closed or commented on, and nothing run on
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
- **Approvals checked twice:** #18, #20, #24, #34, #35, #39, #44, #45, #46, #48, #49, #51, #58,
  #59, #60, #62, #63 (after the A/B), #64, #65.
- **Top issues:** `tl.members` clash (seen in #18 and #75), stale `keypoints_2d_ft2.parquet` under
  `--fresh` (fixed on #31), `test_settings` failing only from a second worktree.
- **Merge order,** with #33 put back.

## Not checked twice

Taken on the first review's word and green CI: #17, #19, #23, #25, #27 to #30, #36 to #38, #40 to
#43, #47, #53 to #57, #66 to #76, #78 to #86, and top issues 4 to 7. For the removals (#36 to
#43), a search found no live reference to a deleted file.

## Decisions for the owner

Recommendations: #36 over #77; drop `--team-by-colour`, 08f and the `teams` stage together (the
render never passes the flag); #63 and #29 after their play-1 checks; game facts from #31's
`meta.yaml` with #39's checks and an `offence:` key; keep `05x` and `05z` until compared. The
licence questions (AGPL, CC BY-NC) are the owner's.

## Learned

A review of open pull requests goes stale within the hour: compare each verdict's time with the
branch's last commit.

## In the code today

None of the swarm PRs is merged.

## Related

- [Pipeline runs and versions](../pipeline-and-versions.md) · **Concepts:** [Identity](../../Concepts/identity.md), [Cameras](../../Concepts/cameras.md), [Render and viewer](../../Concepts/render-and-viewer.md)
