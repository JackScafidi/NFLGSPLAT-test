---
type: journal
date: 2026-11-30
---

# Remote runs: built, and proven with stand-in jobs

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
- `remote status`, run on the laptop, reached the agent and listed the PC's two
  stand-in jobs.
- A 10-second PyTorch job on the RTX 2060, started through WMI on the PC, ran.
- The same job, started from the laptop over SSH with the agent's own detached
  start, ran in session 0 with the GPU: 1529 multiplications of 4000 x 4000
  matrices queued in 10 s, all of the last result finite.

- The `main` ruleset is active (read back through GitHub's API): a pull request
  with 0 approvals, no force pushes, no deletion, nobody on the bypass list.
- GitHub's host key is saved on the PC; its fingerprint matches the one GitHub's
  API gives. The publishing key is made; before it was added GitHub answered
  `Permission denied (publickey)`.
- With the key added, the installed agent published both stand-in jobs, run on the
  PC. Read back from GitHub, each `results/` branch holds exactly `README.md`,
  `measures.json` and `render.mp4`, and the video's hash equals the PC's file.
- An empty commit pushed to `main` with the same key was refused (`GH013`,
  changes must be made through a pull request); `main` did not move.

- The gate's `fake connected` case, run from the laptop over SSH (3 min 9 s):
  done, and published by the job itself, at each stage and at the end. Its value
  equals the shorter run's, which did the same work.

- `gate run-all`, which runs every case but the shutdowns unattended: 1988 passed,
  20 skipped on Windows; 401 passed, 2 skipped (remote tests) on Linux. Thirteen of its
  safeguards were broken on purpose and tests caught each. On the PC, a real
  console window ran two commands and closed with everything in it, and the saved
  Wi-Fi names were found. `conhost` mangled a path at the end of its command line, so
  the line now goes through a variable.
- `gate run-all` on the laptop: all 11 cases passed. Every job is done and published
  by itself; all `fake` values are equal, and all `gpu` values are identical
  (0.10241810474544763). The PC's SSH log agrees: in the four Wi-Fi cases the laptop
  made no login for the last 182, 98, 199 and 116 s of the job (`fake` early and mid,
  `gpu` early and mid), and none for 43 to 79 s after it.
- The four shutdown cases, by hand: all passed with the same values. The laptop made
  no login from each job's first 2 s until 148 to 236 s after its end. The laptop may
  have been back on before the end of `fake shutdown-early`; it was not yet in contact.
  After one of its restarts the laptop's Tailscale took minutes to reach the PC.

- Power cut (`fake power`): the plug was switched off in the second of four stages (17
  of its 20 steps logged; Windows logged event 41, an unclean restart). The PC came back
  by itself, the job read `interrupted`, and `--resume` started at that second stage, not
  the first. It finished, published itself, and its value equals the other `fake` runs.
  The agent logged no errors, and Git found no damage in the PC's repositories.
- A 50 MB random file, sent from the laptop by `scp` and fetched back: equal SHA-256 on
  the laptop, the PC and the returned copy, at about 47 and 51 MB/s.

## What it means

- On Windows, a job started this way outlives a session that Windows ends as a
  whole, which is how the SSH server ends one. That was a simulation; the real
  gate then passed (below).
- A job started over SSH can use the GPU. It was not tested with nobody signed
  in, because the PC signs itself in.
- The disconnect gate has passed: a job started from the laptop finishes and
  publishes itself whether the laptop stays, closes the window, loses Wi-Fi or is
  shut down.
- A job that loses power resumes where it was.
- Not tested: a real play.
- A same-size edit made in the same instant as a `git add` was missed while the
  copied index had a new timestamp. Keeping the timestamp fixed it; a test
  loops over the case.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Render and viewer](../Concepts/render-and-viewer.md)
- **Decisions:** [0019: Run plays from the laptop, on the PC](../Decisions/0019-remote-runs.md)
