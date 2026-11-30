---
type: reference
date: 2026-11-30
---

# Remote runs

Edit on the laptop, process on the PC, read the results on GitHub
([decision 0019](../Decisions/0019-remote-runs.md),
[design](../Superpowers/specs/2026-11-29-remote-runs-design.md)).

**No real play has run this way yet.** The disconnect and power-cut tests have
passed on the real machines, with stand-in jobs. No result counts until every
check at the end passes.

## Commands (laptop, repo root, the project's venv)

```powershell
python -m nfl_gsplat.remote --help
```

| Command | Does |
| --- | --- |
| `up` | Waits for the PC after you switch the plug on in Alexa |
| `run <play>` | Sends the code and inputs, confirms them by hash, starts the job. `--again` runs finished code in a new folder; `--shutdown-after` shuts the PC down once the results are published |
| `status` | The PC's jobs, or what is on GitHub when the PC is off |
| `logs [job] [-f]` | A job's log. Ctrl-C stops following, not the job |
| `fetch [job]` | The published results. `--from-pc` copies the rest over SSH |
| `stop` | Stops the job; the same `run` resumes it |
| `publish [job]` | Publishes again after a failed push |
| `down` | Shuts Windows down. Give it another minute, then switch the plug off |
| `gate run <fake or gpu> <case>`, `gate run-all`, `gate check` | The disconnect tests (below) |
| `install` | Puts this code's agent on the PC. Needed after any change to `nfl_gsplat/remote/pc/` |

A play is a file in `configs/plays/`. Quote words YAML reads as true or false,
such as `'NO'` for New Orleans. What else a run reads is in
`configs/remote_inputs.yaml`; the laptop holds the master copies
([play 1's inputs](play-1-inputs.md)).

## What a run does

- Uncommitted edits are included, and recorded in the job's `changes.patch`.
- Media and files over 5 MB travel beside the code, not through Git. A file that
  looks like a secret stops the run.
- Changed code or inputs get a new run folder and a full run. The same code and
  inputs resume an unfinished run.
- One job runs at a time. Inputs are not replaced while a job runs.

## What is public

Only these three files, on the branch `results/<job id>`:

| File | Holds |
| --- | --- |
| `README.md` | State, stage, times, play, base commit, number of edited files, checks |
| `measures.json` | 07l's whole-play numbers |
| `render.mp4` | The drawn-field render, 720p |

Footage, the stitched-field render, frames, diagnostics, play data, logs and
your edits stay on the PC. A public push cannot be fully taken back, so the PC
checks the names and contents right before each push.

## Setup

### The laptop

1. Copy `remote.example.yaml` to `remote.yaml` and fill it in. Git ignores it.
2. `python -m nfl_gsplat.remote install`
3. `python -m nfl_gsplat.remote status`

### The PC's `C:\nflg\pc.json`

`install` writes a first version. Check every path:

| Key | Meaning |
| --- | --- |
| `data_root`, `third_party` | Where inputs and runs go. Full paths |
| `python_nflgsplat`, `python_smplx` | The pipeline's two interpreters (both the same in one environment) |
| `bash`, `git` | Git Bash and Git. Not WSL's bash |
| `results_url` | `git@github.com:OWNER/REPOSITORY.git`. Null: nothing is published |
| `deploy_key` | The key file below |
| `min_free_gb` | `run` refuses under this |

### Publishing (do these in order)

1. On GitHub, in Settings, Rules, Rulesets: a new branch ruleset on the default
   branch that requires a pull request (with 0 approvals, or you cannot merge
   your own) and blocks force pushes and deletions.
   Leave deploy keys off the bypass list. A deploy key can write to the whole
   repository, so this comes first.
2. On the PC, make a key with no passphrase (it is used with nobody there), and
   let only you, administrators and Windows read it:

```powershell
ssh-keygen -t ed25519 -f C:\nflg\deploy_key -C "nflg results" -N '""'
```

```powershell
icacls C:\nflg\deploy_key /inheritance:r /grant "${env:USERNAME}:F" "*S-1-5-32-544:F" "*S-1-5-18:F"
```

3. On GitHub, in Settings, Deploy keys: add `C:\nflg\deploy_key.pub` and allow
   write access. Never share the file without `.pub`.
4. Save GitHub's host key, and compare the fingerprint it prints with the one
   in GitHub's documentation ("GitHub's SSH key fingerprints"). Use Git's
   `ssh-keyscan`: Windows' own (9.5) fails against GitHub and leaves an empty
   file.

```powershell
& "C:\Program Files\Git\usr\bin\ssh-keyscan.exe" -t ed25519 github.com | Out-File -Encoding ascii C:\nflg\known_hosts
```

```powershell
ssh-keygen -lf C:\nflg\known_hosts
```

5. Set `results_url` and `deploy_key` in `pc.json`.

### Power

- BIOS: *Restore on AC/Power Loss* set to *Power On*. Fast Startup off.
- Keep the plug out of Alexa groups and "turn everything off" routines.
- The owner turned on auto sign-in (2026-11-30). Anyone who starts the PC gets a
  signed-in desktop.

## Checks on the real machines

Record each in the journal. Any failure: no result counts; stop and fix it.

- [x] `ssh nflpc` from the laptop with the key (2026-11-30)
- [x] SSH password login turned off (2026-11-30)
- [x] `ssh nflpc` again, now that only keys are accepted (2026-11-30)
- [x] The PC boots from the plug and signs itself in; the laptop then reaches
  the GPU (owner's report, 2026-11-30)
- [x] `install`, then a 50 MB file sent and fetched with equal hashes (2026-11-30)
- [x] A PyTorch CUDA job started over SSH sees the GPU (2026-11-30). (The owner
  chose auto sign-in, so it no longer has to work with nobody signed in.)
- [x] The deploy key pushes a `results/` branch and is refused on `main`
  (2026-11-30)
- [x] The disconnect gate: `gate check` says it has passed (2026-11-30)
- [x] Power cut during a fake job (`gate run fake power`): it reads
  `interrupted`, and the same command with `--resume` finishes it (2026-11-30)

## The disconnect gate

A stand-in job of about three minutes, with no footage, goes through the real
path. Set up publishing first: a job that isn't published fails its case.

```powershell
python -m nfl_gsplat.remote gate run fake connected
```

Each command says what to do next. Run these, one at a time:

| Kind | Cases |
| --- | --- |
| `fake` | `connected`, `window-early`, `window-mid`, `network-early`, `network-mid`, `shutdown-early`, `shutdown-mid` |
| `gpu` | The same, and `connected-2` |

`gate check` compares each result with the connected runs: exactly for `fake`,
and for `gpu` within the spread of its two connected runs (or 0.01 %). The
newest run of a case counts. `fake power` is the power-cut test, judged by hand.

Everything but the four shutdown cases can run unattended, on the laptop, in
about 45 minutes:

```powershell
python -m nfl_gsplat.remote gate run-all
```

- The laptop must be plugged in, on Wi-Fi with no network cable, and left alone.
  It goes offline for several short spells.
- It tries the Wi-Fi off and on once before any job depends on it. `--wifi NAME`
  names the saved network if Windows calls it something else.
- A case counts only if the runner saw the disconnect happen. If it cannot
  confirm one, it stops that job, so the job cannot pass.
- It stops at the first failure. Starting it again skips what passed (recorded in
  `gate.json` in `results_dir`).
- If it ends with the Wi-Fi off, turn it on by hand.

## Known gaps

From the review on 2026-11-30, all minor and not fixed yet:

- Uploads can replace a shared input in the moment between a start's check and
  its worker taking over.
- One unreadable `job.json` breaks `status`, `run`, `stop` and `down`.
- `LIVE_LO` with `END_LIVE` crashes 07l (older than this), so the measures read
  `missing`.
- Secret checks cover changed files by name, not folders or the listed inputs.
- `ssh` and `scp` can hang if the laptop drops mid-command. Add
  `ServerAliveInterval` to the laptop's SSH config.
- Each file is its own `scp`, so the first send of SMPLest-X is slow.
- A worker that fails before it starts its job leaves nothing in
  `agent-errors.log`.
- During the last publish, `down` and `stop` give confusing answers.
- An interrupted job's page says `running` until it is resumed or published.
- A resumed run's earlier diagnostics stay with the earlier job.
- `logs > file` can fail on characters the console encoding lacks.
- Changing the PC's Python environment does not start a new run folder. Use
  `--again`.

## Related

- **Concepts:** [Play data](../Concepts/play-data.md), [Render and viewer](../Concepts/render-and-viewer.md)
- **Decisions:** [0019](../Decisions/0019-remote-runs.md), [0014](../Decisions/0014-machine-settings-layer.md)
- **Plan:** [Remote runs](../Superpowers/plans/2026-11-29-remote-runs.md)
