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

## What it means

- On Windows, a job started this way outlives a session that Windows ends as a
  whole, which is how the SSH server ends one. That is a simulation: the real
  disconnect gate has not run.
- Not tested: GPU work with nobody logged in, `scp` to the PC, a push with the
  deploy key, and a real play.
- A same-size edit made in the same instant as a `git add` was missed while the
  copied index had a new timestamp. Keeping the timestamp fixed it; a test
  loops over the case.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Render and viewer](../Concepts/render-and-viewer.md)
- **Decisions:** [0019: Run plays from the laptop, on the PC](../Decisions/0019-remote-runs.md)
