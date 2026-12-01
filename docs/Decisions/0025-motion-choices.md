---
type: decision
status: accepted
date: 2026-11-30
---

# 0025: Motion choices: the weighing step, set men, feet and the view

## Context

Choices 1 to 5 are the foundations ([0023](0023-data-foundations.md)). These apply them to
motion: 6, 15, 7, 8 and 9. Choices 10 to 14 are in [0027](0027-play-data-choices.md). The
owner settled them one at a time on 2026-11-30; the options that lost stay here with why.

## Decision

### 6. Where the labels come from (settled 2026-11-30: B and D together)

| Option | For | Against |
| --- | --- | --- |
| A. Each step records what it changed | Exact reasons | A step nobody thought of stays invisible |
| **B. Compare the body before and after each step** | Catches every step, no edits to them | Shows that it changed, not why |
| C. Steps declare, and a comparison checks them | Undeclared change fails | Work on code to be replaced |
| **D. The weighing step reports its own shares** | Continuous; no labels to attach | That step does not exist yet |

**The owner's rule:** both, and a step may change the body only in proportion to its share of
the weight, like a Kalman filter. So B checks D: the move a step makes must equal its
weight times its disagreement with the body. A bigger move is an error and is reported.
Example: predicted 10.00 m within 20 cm, sideline reads 10.30 within 10: weight 0.80, so the
body moves 24 cm, to 10.24 within 8.9. An endzone reading of 10.10 within 40 then has
weight 0.05 and moves it 0.7 cm back. Shares: prediction 19 %, sideline 76, endzone 5.

### 15. How the weighing step is built (settled 2026-11-30: B; added with choice 6)

| Option | For | Against |
| --- | --- | --- |
| A. Plain Kalman, forward only | Simplest | Cannot use what comes later: no both-ends piles |
| **B. Kalman forward and backward** | Both ends built in; every move and share can be checked | More parts to get right |
| C. One big solve | Best at shared errors and camera geometry | Heavy; hard to see why a man moved |

What a plain filter gets wrong, and what is added, one at a time:

1. Forward only: run backward too and combine.
2. One bad reading pulls too hard: the further from the rest, the less it counts, never zero.
3. One path: keep several when two men could be swapped, each with a weight.
4. One kind of motion: blend set, running, cutting, contact and in the air by likelihood.
5. Repeated mistakes look like new evidence (10 frames 10 cm off would claim 3.2 cm): also
   estimate each camera's and each man's steady error, from the baseline (choice 4).

6. Added with choice 10: for an unread man, a map of where he is not.

- Tracks each man's hips and both feet first (position, height, speed), then the other joints.
- Each addition is tested on made-up motion with a known answer, then against today's
  pipeline on play 1. One that does not beat the version without it stays out.
- It can test its own errors with no marks: its surprises should have the size it claimed.
- `nfl_gsplat/ball/kalman_3d.py` is a forward filter for the ball, unused by the pipeline.

### 7. Set men as evidence (settled 2026-11-30: A and D, learned and capped)

| Option | For | Against |
| --- | --- | --- |
| **A. Measure error from set men** | Distorts nobody | Alone, no help for a hidden guard |
| B. Judge set from readings alone | Purely from the film | Poor readings cannot tell still from noisy |
| C. Add the rule, with a picked strength | Helps hidden men | A guess; the rule gets broken |
| **D. Add the rule, learned and capped** | Its strength comes from real play | Needs tracking data |

- The owner took D only if the data is real. It is:
  [NFL tracking data](../Reference/nfl-tracking-data.md), checked the same day. Not yet
  downloaded; until then A and B.
- Worth at most one ordinary reading of that man, so clear movement wins. It enters as the
  likelihood of a kind of motion, not as a reading on every frame, which would add up.
- Linemen, tight ends and set receivers start likely; the quarterback and the man in motion
  much less; defenders have no rule. It fades over the uncertain snap (388 to 396).
- Hips only: the chips are in the shoulder pads. Feet use the baseline (choice 4).
- Test: a made-up man still to frame 100 who then sprints must not move before 100 by more
  than his stated error.

### 8. Feet (settled 2026-11-30: B, planted as capped evidence)

Already settled: no lock, the trained ankle and foot points (0024), the baseline (choice 4).

| Option | For | Against |
| --- | --- | --- |
| A. No planted kind of motion | Assumes nothing | Smooth motion smears every stop and makes sliding itself |
| **B. Planted as capped evidence** | Keeps a stop the readings show | Could slightly favor stops |
| C. Planted as a rule | No sliding | The lock the owner ruled out |

- Starts from the readings: no slowing read, nothing planted. At most one ordinary reading, entered
  like set (choice 7).
- Never bends a leg to reach a spot. Engaged men count less: their feet do slide.
- Unread feet are worked out from before and after, with an error that grows between.
- On sprinters the present detector shows no stop, so B does nothing there until 0024.
- Agreed: 18 of the 30 test body-frames are three runs of 6 frames in a row (single frames
  cannot show a plant), 12 are singles.

### 9. The 3D view when legs are uncertain (settled 2026-11-30: B)

| Option | For | Against |
| --- | --- | --- |
| A. Likeliest body, all joints alike | Cleanest | A guess looks like a reading |
| **B. Likeliest body, uncertainty on request** | Clean by default, honest when looked at | The default still hides it |
| C. Always fade uncertain parts | No mistaking a guess | Runners' legs fade in and out |
| D. Keep the gait as an option | Smooth | Invented motion stays in the product |

The likeliest leg comes from its readings, then the frames around it, then the body (bone
lengths, joint limits), then typical poses with the least weight. No running cycle. One
switch colors each part by its error; a click on a man shows the shares. Until 0024 works,
runners may slide and look stiff.

## Consequences

- Hard rules in placement and identity become weights in one filter. It is the largest piece
  of work in [the stages](../Superpowers/plans/2026-11-30-foundations-build-stages.md).

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Feet](../Concepts/feet.md), [Ball](../Concepts/ball.md), [Identity](../Concepts/identity.md)
