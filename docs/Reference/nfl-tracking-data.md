---
type: reference
date: 2026-11-30
---

# NFL tracking data we may test against

Read on the sources' own pages on 2026-11-30. **Nothing has been downloaded or opened.** Each
needs the owner's Kaggle account and acceptance of its rules.

| Set | Covers | Matches NFL+ film? |
| --- | --- | --- |
| [Big Data Bowl 2025](https://www.kaggle.com/competitions/nfl-big-data-bowl-2025/data) | 2022 season, weeks 1 to 9 (weeks from papers using it). Every player and the ball; frames before, during and after the snap; events (snap, release, catch, tackle); names and numbers | **Yes.** Its `gameId` and `playId` join to nflverse, and NFL Pro lists All-22 for every game [back to 2022](https://www.nfl.com/news/launch-of-nfl-pro-highlights-third-season-of-nfl) (a 2024 page; check in the app) |
| [Big Data Bowl 2026](https://www.kaggle.com/competitions/nfl-big-data-bowl-2026-analytics/data) | 2023 season, weeks 1 to 18; passes only, some players | Yes, but partial |
| [Helmet Assignment](https://www.kaggle.com/competitions/nfl-health-and-safety-helmet-assignment/data) | Its own sideline and endzone videos, every helmet labelled, 22 men tracked, events | No: its own plays under its own ids. **The video starts 10 frames before the snap**, so there is no pre-snap baseline in it. Its two views are aligned to within 3 frames |

- **Not covered:** 2024, so not play 1 (BAL at KC, week 1). Never: feet, hands, heights.
- **What it measures:** chips in the shoulder pads, and in the ball, 10 times a second. The
  league says within inches; no independent test was found. A pad is not a hip.
- **Licence (2025 set):** CC BY-NC 4.0, non-commercial, academic research allowed. It must
  not be redistributed: never in the public repository.
- **Use:** as a judge, and to learn from. Never as an input to a play's reconstruction.
- `scripts/07_fetch_helmet_dataset.py` says the Big Data Bowl was rejected. It looked at the 2026
  set only.

**Who was on the field** is separate: nflverse's participation list
([docs](https://search.r-project.org/CRAN/refmans/nflreadr/html/load_participation.html))
covers 2016 on, 2023 and 2024 included, from FTN Data after each season ends (CC-BY-SA 4.0,
credit FTN). A game of the season in progress has none. `identity/participation.py` reads it.

## Related

- **Concepts:** [Placement](../Concepts/placement.md), [Play events](../Concepts/play-events.md), [Ball](../Concepts/ball.md)
- **Decisions:** [0023, choice 5](../Decisions/0023-data-foundations.md), [0025, choice 7](../Decisions/0025-motion-choices.md)
