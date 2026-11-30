---
type: journal
date: 2026-11-30
---

# Remote runs: built, not yet proven on the real machines

## What was done

- Built tasks 1 to 9 of the [plan](../Superpowers/plans/2026-11-29-remote-runs.md)
  on the branch `remote/runs`: `nfl_gsplat/remote/` and its tests. How to use
  it: [Remote runs](../Reference/remote-runs.md).
- `08x`, SMPLest-X and the facing prior now take their folders from the
  settings. New setting: `third_party`.

## What was measured

- CPU suite on Windows: 1872 passed, 20 skipped (1558 before). Ruff passes.
- The remote tests on Linux (WSL, Python 3.14): 292 passed, with a stand-in for
  ffmpeg.
- Eight safeguards were broken on purpose (the detached start, the
  kill-on-close tree, both locks, and others). Six tests caught theirs at once;
  two gaps got new tests, and now all eight are caught.
- The agent's command lines ran through `cmd.exe` on the PC, as its SSH server
  runs them.
- A fresh review of the whole branch found no way for footage to be published,
  and seven important problems. Those, and one minor one (the last), are now
  fixed, with tests that failed first:
  - a power cut could leave the PC's checkout or code storage unusable;
  - resuming trusted a half-copied clip or a half-written frame;
  - required inputs could be satisfied by the wrong files (`.gitkeep`);
  - unquoted YAML words such as `NO` became `False`;
  - `from_paint: false` and `SEED_FROM` cannot work remotely and are now refused;
  - an input removed on the laptop stayed in effect on the PC;
  - received files are now on the disk before their hash is remembered.
- After the fixes: 1917 passed, 20 skipped on Windows; 335 remote tests passed
  on Linux. The power-cut and removed-input fixes were each broken on purpose, and a
  test caught each.
- From the laptop, `ssh nflpc nvidia-smi` worked, with the key (the PC's SSH log
  shows `Accepted publickey`). Someone was logged in to the PC at the time.

- The stand-in job for the disconnect gate (`remote gate`) is built: 1949 passed,
  20 skipped on Windows. Six of its safeguards were broken on purpose and tests
  caught each. Both kinds ran end to end through the agent installed on the PC
  (from the PC, not over SSH), with the trial NumPy 2 environment.
- The laptop installed the agent over SSH, which is the first real `scp` to the
  PC.
- A 10-second PyTorch job on the RTX 2060, started through WMI on the PC, ran.

## What it means

- On Windows, a job started this way outlives a session that Windows ends as a
  whole, which is how the SSH server ends one. That is a simulation: the real
  disconnect gate has not run.
- Not tested: a GPU job started over SSH, a push with the deploy key, the
  disconnect gate and a real play.
- A same-size edit made in the same instant as a `git add` was missed while the
  copied index had a new timestamp. Keeping the timestamp fixed it; a test
  loops over the case.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Render and viewer](../Concepts/render-and-viewer.md)
- **Decisions:** [0019: Run plays from the laptop, on the PC](../Decisions/0019-remote-runs.md)
