---
type: state
date: 2026-12-16
as-of-work: 2026-09-26 (play 1, v122)
---

# Current state

Play 1 renders as a full 11-on-11 3D recreation from snap to whistle (v122,
2026-09-26). It is the only play worked through end to end. The output is a
video plus a joints file for the viewer, not yet the play data the goal asks
for. No play has run on this PC yet: the footage, weights and play folders are
on the previous developer's machine. [Remote runs](Reference/remote-runs.md)
(laptop to PC) are proven with stand-in jobs; next is
[play 1's inputs](Reference/play-1-inputs.md).

## Against the goal

The goal: two broadcast clips in; a clean 3D recreation and every object's
location on every frame out.

| Object | Located today? | Where the work is |
| --- | --- | --- |
| [Player body (root)](Concepts/player-body.md) | Yes. Two-camera triangulation where both cameras see the player; one camera's box bottom otherwise. | [Placement](Findings/placement.md), [tracking and pairing](Findings/tracking-and-pairing.md) |
| [Player head](Concepts/head.md) | Yes, as a SMPL-X joint; drives the viewer's first-person view | [Render and viewer](Findings/render-and-viewer.md) |
| [Player hands](Concepts/hands.md) | Wrists only; hand poses are zero | [Pose](Findings/pose.md) |
| [Player feet](Concepts/feet.md) | Ankles only, plus a foot-lock rule | [Pose](Findings/pose.md), [placement](Findings/placement.md) |
| [Ball](Concepts/ball.md) | Placed from the bodies, with release and catch frames typed in by hand | [Ball and play events](Findings/ball-and-play-events.md) |
| [Referees](Concepts/referees.md) | Not tracked as separate bodies; one generic avatar | [Decision 0008](Decisions/0008-officials-not-by-shirt-stripes.md) |
| [Player identity](Concepts/identity.md) | Team from kit colour, jersey and roster name; ID folds made by hand on the film | [Identity and teams](Findings/identity-and-teams.md) |

| Layer | State |
| --- | --- |
| 1, extraction ([play data](Concepts/play-data.md)) | Works for play 1 through `scripts/pipeline_play.sh` (about 30 stages, two Python environments). Machine paths and interpreters now come from `local.yaml` ([0014](Decisions/0014-machine-settings-layer.md)); on the PC, `pc.json` names the one-environment trial ([0016](Decisions/0016-one-numpy-2-environment.md)) for both, untried on a real play. The [play data format](Reference/play-data-format.md) is built (stage 1), but the pipeline doesn't write it yet. |
| 4, viewing ([render and viewer](Concepts/render-and-viewer.md)) | 1080p render (`scripts/05k_render_hifi.py`) and the browser viewer (`viewer/play_room.html`, hardcoded to play 1). |
| 2 and 3 | Not started, by decision ([0002](Decisions/0002-layers-1-and-4-first.md)). |

## Play 1 at v122 (2026-09-26)

Measured on the live tables (from the [last entry](Findings/pipeline-and-versions.md)):

- **[Census](Concepts/census.md)** (bodies per team against 11): 0.00 from snap to whistle, every
  frame 11 on 11. Clip frames at 11 on 11: 390 of 401.
- **Steps** 20 / 0, **hops** 0, **surges** 4.3 %.

Known defects, in the order a viewer would notice them:

1. After the whistle (frames 602 to 615) the pile's depths are off, and track
   69 draws a twelfth Raven at 610 to 615.
2. The right guard flickers out at 342 to 344, before the snap.
3. Two frames with 12 KC players, at 215 to 216.
4. Poses in piles.

## What was delivered, and where it is

- Three private claude.ai artifacts owned by the previous developer: a
  showcase, the Film Room viewer and a write-up (links in the last
  [pipeline-and-versions](Findings/pipeline-and-versions.md) entry). They are
  likely not visible from this account.
- Videos in `C:/Users/sumedh/diag/` on the previous machine. None are on this PC.

## Next

The [Foundations plan](https://claude.ai/artifact/K7SoiabWPzAFs2HgP2Ekpz):
foundations, then the play data contract, measurement, every object, breadth.

Decided 2026-11-30: the camera data decides, and rules only weigh in ([0022](Decisions/0022-camera-data-decides.md)
to [0027](Decisions/0027-play-data-choices.md)). The order is in the
[build stages](Superpowers/plans/2026-11-30-foundations-build-stages.md). Stage 1, the play data
format, is built and merged (2026-12-02, with [0028](Decisions/0028-play-data-format-questions.md));
next is stage 2, before and after: keep the body at each step and write what each moved.

First blocker: play 1's inputs aren't all here. SMPL-X, VPoser, the SMPLest-X
weights and the rosters are on the laptop and checked, and the PC's environment
has the pose stage's packages (2026-12-17); the two clips are still to come. See [the checklist](Reference/play-1-inputs.md), which now includes the
play's `meta.yaml` ([0030](Decisions/0030-one-source-for-game-facts.md), accepted), whose
`offence:` the owner still fills in. The pipeline reads RED, WHITE, OFFENCE, SEASON and WEEK
from it and stops when the environment disagrees.
The [review of 2026-12-15](Findings/pipeline-and-versions/2026-12-15-codebase-review-before-play-1-runs-here.md)
and [the wider one](Findings/pipeline-and-versions/2026-12-16-wider-review-and-fixes.md)
list what to watch on that run. The swarm PRs are merged (2026-12-16, in
[the verdicts'](Findings/pipeline-and-versions/2026-12-16-second-look-at-the-swarm-pr-review.md)
order) except #29 and #63, which wait for their play-1 checks; until the stages move to the
runner, re-run with `--fresh` whenever an early stage re-runs.

## Older open items

The open items of 2026-09-10, kept for their measurements, are in
[a finding](Findings/pipeline-and-versions/2026-09-10-open-items-on-10-september.md).
