---
type: plan
date: 2026-11-30
status: proposed
---

# Build stages from the settled foundations

Replaces [the first stages](2026-11-30-motion-and-play-data-stages.md), which keep the
baseline numbers and what was rejected. Built from decisions
[0022](../../Decisions/0022-camera-data-decides.md) to
[0027](../../Decisions/0027-play-data-choices.md). One stage at a time, tests first, each
shown to the owner before the next. Every change stays off until it beats what it replaces.

## What checking the choices against each other found

| Gap | What the plan does |
| --- | --- |
| A rule worth "one ordinary reading" on every frame adds up over 60 frames: the repeated-evidence mistake of choice 15 | Set and planted enter only as the likelihood of a kind of motion, never as readings. The other caps (hands and ball) also share one total per man and frame |
| The two clips are lined up to a whole frame. Half a frame at 8 m/s is 7 cm | The offset between cameras becomes part of the steady error it estimates |
| The truth play will be tuned on, so it cannot be the last test | Teach, tune and test games are split in one file before anything is used |
| Picking frames by kind (contact, pile) needs someone to watch | Chosen from tracking in the 2022 games |
| Nothing said how weighed joints become a body | Stage 14 |
| Officials were a model, not men | They are tracked as men without names |

## Before any footage

| Stage | Change | Why (reviewed apart) | Risk in the change | Passes when |
| --- | --- | --- | --- | --- |
| 1. Play data format | One file per play: per joint and frame, position, error with direction, shares, cameras, what moved it | Choices 1, 2, 6. Today's results are spread over stage files | Fixing a format too early | Today's export and a made-up filter result both fit; a reader checks it |
| 2. Before and after | Keep the body at each step of today's pipeline and write what each moved | 0022: nothing shows what is invented | Memory on a full play | A made-up step that moves a joint 10 cm is caught and named |
| 3. Ruler | Film distance per camera, hidden readings, stillness, surges, turns; split by what moved it | Planted 36 % was the invented gait | A ruler can be gamed | Known errors put in by hand come back out |
| 4. Small fixes | Names starting with P; number 0; events carry their source; no default ball height | Proven in the code (D1(a), D2, D3) | `gaze.look_table` reads the ball | Mahomes is named, 0 is drawn, no other output changes |
| 5. Filter core | Kalman forward and backward for one man from two cameras, errors with direction, shares, the owner's check: move equals weight times disagreement | Choices 6 and 15 | Wrong camera geometry hides in made-up data | Made-up man recovered; two-thirds inside its error; the still-then-sprint test; a tampered step is reported |
| 6. Additions, one each | a. far readings count less; b. steady errors and the clip offset; c. blended motion; d. turf, baseline and gravity | Each answers a named failure of a plain filter | They interact | Each beats the filter without it on its own failure, and worsens no other test |
| 7. Marking tool | A local page: 17 points, three kinds of mark, officials' and ball boxes; blank for tests, pre-placed for training | 0024 | Slow to use | Marks on a drawn picture come back within a pixel; nothing leaves the PC |

Stages 5 and 6 use made-up motion only, so they can fail cheaply. Piles, the ball, names and
events were here in the first draft and moved to 12 and 13: building them before seeing how
real readings fail would be guessing.

## With footage

| Stage | Change | Why (reviewed apart) | Risk in the change | Passes when |
| --- | --- | --- | --- | --- |
| 8. Play 1 as it is | Run today's pipeline unchanged, then with the gait, lock and posed arms off | Proves this PC; also decision 0016 | Missing inputs; no `ft2` keypoints | Compared with v122; every difference explained |
| 9. Test marks | 30 body-frames on play 1 | Choice 5: feet and hands have no other truth | Marker habits | A repeat of some marks gives the marking error |
| 10. Truth play | One 2022 play: cameras from paint, tracking lined up by the snap, checked by the ball | 0026 | An alignment error looks like ours | The two checks agree within 3 film frames |
| 11. Filter on both plays | Stages 5 and 6 on real readings (hips and feet), beside today's pipeline | Nothing above is proven on film | The largest step; errors may be overconfident | Closer to marks and tracking than today; its surprises are the size it claims |
| 12. Who is who | Readings shared across men, several paths, piles from both ends, where he is not | Choices 3 and 10; the owner's pile idea | One wrong man spoils the others' leftovers | A seen man hidden on purpose is found, better than a straight line; names right on the truth play |
| 13. Ball, hands, names, events | The same filter: the ball's motions; hands and ball in one step; name shares; event times | Choices 11 to 14 | Circles between them | Different starting guesses end in one answer; unread stays unsure |
| 14. Bodies | Fit the 3D body to weighed joints with their errors | The view and hands need a body | The body model's guess creeps in | Read joints stay within their error |
| 15. Motion learned | Kinds of motion by position from tracking, set strength included | Choice 7 (learned, capped) | Pads are not hips | Better on games held out |
| 16. Officials model | Boxes from people with no tracked man near, checked on film | No officials located today; stripes failed | Wrong boxes repeat | Seven found on held-out games |
| 17. Our YOLO | Batches of about 10 frames until the score stops rising | 0024 | Hours of marking for no gain | Beats pretrained YOLO and improves the 3D body on held-back games |
| 18. View | Uncertainty switch, shares on a click, fading to a patch | Choices 9 and 10 | A default view hides doubt | The owner checks it |
| 19. Nothing typed | Remove each typed input; count corrections | Choice 5 | Piles may never reach zero | Zero corrections on plays it has never seen, and the judge predicts its own error |

Stage 17 can start once 9 says YOLO is what loses the feet. If it is not, the hours are saved.
Stages 2 and 3 reuse `05t`, `07l`, `07m` and `09d` where they already measure the thing.

## Not planned

- Publishing models or data taught by tracking: the licence is non-commercial.
- Tuning the gait, the lock or the posed arms: they leave.
- Officials' joints beyond pretrained YOLO, fingers, air drag.

## Related

- **Concepts:** [Placement](../../Concepts/placement.md), [Feet](../../Concepts/feet.md), [Ball](../../Concepts/ball.md), [Play data](../../Concepts/play-data.md), [Referees](../../Concepts/referees.md)
- **Stage 1's design:** [play data format](../specs/2026-12-01-play-data-format-design.md) (draft)
- **Decisions:** [0023](../../Decisions/0023-data-foundations.md), [0024](../../Decisions/0024-football-keypoint-model.md), [0025](../../Decisions/0025-motion-choices.md), [0026](../../Decisions/0026-league-tracking-teaches.md)
