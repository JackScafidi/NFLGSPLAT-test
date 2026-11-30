---
type: findings
date: 2026-09-08
subject: identity-and-teams
play: play 1 unless it says otherwise
---

# One roster player, one avatar at a time

Moved word for word. [Identity and teams](../identity-and-teams.md) · [untouched original](../../Archive/findings-2026-09/identity-and-teams.md)

## One roster player, one avatar at a time (2026-09-08)

The identity cache on v16 carried four names on two overlapping ids each:
"Harrison Butker" (#7 -- the kicker, on a 2nd-and-20) on ids 16 and 17
for 616 frames, Isiah Pacheco (#10) on 5 and 37 for 278, Marquise Brown
(#5) on 53 and 89, Nelson Agholor on 79 and 82. 08c names every id on its
own from its jersey vote, so two tracks that both read "7" are both the
kicker, and the render draws him twice. The vote counts behind a winner
were only logged (`vote_jersey_numbers`), so nothing could rank the two
claims. Now: `jersey_votes_win` / `jersey_votes_total` per row (future
runs), `scripts/08j_jersey_votes.py` for a play whose cache predates them
(the OCR re-voted on the current global ids -- no re-pairing, the pose
caches keyed by id stay valid -- into `jersey_votes.json`), and
`identity.exclusive.exclusive_names` in 08c after `merged` is built: among
ids claiming the same (team, jersey) with overlapping spans the strongest
vote keeps the name, the others lose it (jersey 0, `P<id>`, kit kept); a
tie within 1.5x names neither, since a wrong name is the worse defect.
Play 1 (08j on the CPU, 5 min: 32 (cam, id) keys read a number, the
re-vote agrees with the cached winner on 30): four ids lost a shared
name -- 37 (Pacheco, kept 5), 17 (Butker, kept 16), 89 (Brown, kept 53),
79 (Agholor, kept 82); 22 named. The kept "Butker" is still the kicker on
a 2nd-and-20: `specialist_veto` (K, P, LS unnamed unless `--kicking-play`)
takes that one too.
