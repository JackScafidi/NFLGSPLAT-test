---
type: decision
status: accepted
date: 2026-11-30
---

# 0027: Play data choices: unseen men, names, events, the ball and arms

## Context

Choices 10 to 14, after the foundations ([0023](0023-data-foundations.md)) and motion
([0025](0025-motion-choices.md)). The owner settled them one at a time on
2026-11-30; the options that lost stay here with why.

## Decision

### 10. Men nobody sees (settled 2026-11-30: C, with where he is not)

| Option | For | Against |
| --- | --- | --- |
| A. Leave him out | Only readings | The quarterback is missing for 40 % of the clip |
| B. Always draw him, faded | All 22 there | Points at one spot when he could be anywhere |
| **C. Fade with the error,** to a patch on the turf | Continuous | More to build |
| D. Draw to a limit, then drop | Simple | Pops in and out |

**The owner's idea:** the frames before and after say where he was, and if we know where he
is not, we know where he is.

- **Measured on the site's data** (2026-11-30, frames 340, 480, 540 and 600, 6 m square around
  a man, the other men's bodies as cover): the turf where a standing man would be at least
  40 % covered in **both** cameras is 0.1 to 0.8 m² of 39, or up to 1.7 with bodies 1.4 times
  wider for pads. Nearly nowhere hides a whole man from both.
- **So most unread men are visible but not separated by the detector.** The quarterback under
  center is one: merged into the center's box. A missing detection is therefore not
  evidence that nobody is there. Turf seen in the film where his body would be is.
- **How:** a map of the turf, for unread men only, weighing: how far he can have gone from the
  frames before and after; turf showing; pixels another man explains (no information);
  body pixels nobody explains, where the two cameras' leftovers cross; no shared spots. It
  hands a position and error to the filter: addition 6 of choice 15.
- Eleven a side is evidence, not a rule: no man invented to reach it or deleted to return to it.
- **Test with no marks:** pretend a seen man is unread and compare.
- **Limits:** only as good as the other 21. In a deep pile the patch stays large. Green
  uniforms, painted turf and shadows confuse turf with people. Built after the filter.

### 11. Names (settled 2026-11-30: C, shares)

| Option | For | Against |
| --- | --- | --- |
| A. Read names only | Never a guess | Several men unnamed |
| B. Read names and a list of candidates | Keeps guesses apart | A candidate gets taken as fact |
| **C. Every man has shares across the names** | Continuous; elimination comes by itself | A share can look more certain than it is |

Shares add up both ways: each name belongs to one man. Evidence: number read, uniform, both
ends (M6), the league's on-field list (after its season ends), place and build, play-by-play.
The viewer shows the likeliest name, two when close; the data keeps every share and how much
was read. Play-by-play names the catcher, so checks of names or of the ball's holder run
without it. The truth play tests whether 82 % is right 82 % of the time. The two bugs in D1
(names starting with P, number 0) are plain fixes.

### 12. When things happen (settled 2026-11-30: C, a time with an error)

| Option | For | Against |
| --- | --- | --- |
| A. One detected frame | Simple | Looks exact; every later step trusts it |
| B. Typed | Read by a person | Ruled out by choice 5 |
| **C. A time with an error** | Continuous | Several detectors must work together |

Snap: men leaving set together, the ball, the center's hands. Release, catch: the ball, hands
and arms, men turning. Down: the carrier low and slowing. Play-by-play says which events
happen, not when. The snap and "set" depend on each other: solve together, and different
starting guesses (380, 394, 410) must give the same answer or the error grows. Play 1's typed
frames stay as counted scaffolding and are only compared with. The truth play's tags, 10 a
second, confirm a time to about 3 film frames.

### 13. The ball (settled 2026-11-30: C, one weighed path)

| Option | For | Against |
| --- | --- | --- |
| A. Only where read | Pure | Missing for most of the play |
| B. Two tracks, read and inferred | Keeps guesses apart | Jumps between them |
| **C. One weighed path with error and shares** | Continuous, the men's filter | Needs a detector first |
| D. Placed from bodies (today) | Works now | No error; named the wrong receiver |

Kinds of motion: held (shared across men), in the air (an arc fitted from both ends), loose.
Never put in hands to fill a gap; unread, it follows the likeliest holder with a larger
error. The old film reader saw it on 7 of 36 flight frames and caught the wrong receiver, then
fed a junk flight into v76: so a flight must be long and fast, several are kept with weights,
and few readings pick no receiver. Agreed: one ball box per frame in the owner's marks.

### 14. Posed arms and bodies (settled 2026-11-30: C, hands and ball weigh each other)

| Option | For | Against |
| --- | --- | --- |
| A. Remove them all | Nothing invented | Unread arms fall back on the body model; the ball may float |
| B. Keep where nothing is read | A sensible guess | A hard switch: arms snap |
| **C. Remove; hands and ball are evidence for each other** | Continuous | Could count evidence twice |

The pull is the man's share of holding the ball, at most one ordinary reading. A clearly read
wrist stays; a hidden one is drawn toward a read ball; with neither read both have large
errors. Solved in one step so each reading is used once; test: with neither read, the link must
not make either surer of its place. The posed throw, catch, under-center stance, copied stance and fall go. The fall
always went face down along the run; a tackled man may look half-standing until read.

## Consequences

- The ball needs a detector; the turf map needs each pixel labelled turf or person.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Identity](../Concepts/identity.md), [Play events](../Concepts/play-events.md), [Ball](../Concepts/ball.md), [Hands](../Concepts/hands.md)
