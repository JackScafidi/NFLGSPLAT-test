---
type: reference
date: 2026-11-30
---

# Remote runs

Edit on the laptop, process on the PC, read the results on GitHub
([decision 0019](../Decisions/0019-remote-runs.md),
[design](../Superpowers/specs/2026-11-29-remote-runs-design.md)).

**Not proven on the real machines yet.** Everything below is tested with a fake
pipeline on Windows and Linux. No result counts until the checks at the end
pass.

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
   branch that requires a pull request and blocks force pushes and deletions.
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
   in GitHub's documentation ("GitHub's SSH key fingerprints"):

```powershell
ssh-keyscan -t ed25519 github.com | Out-File -Encoding ascii C:\nflg\known_hosts
```

```powershell
ssh-keygen -lf C:\nflg\known_hosts
```

5. Set `results_url` and `deploy_key` in `pc.json`.

### Power

- BIOS: *Restore on AC/Power Loss* set to *Power On*. Fast Startup off.
- Keep the plug out of Alexa groups and "turn everything off" routines.
- Leave auto-login off unless the GPU check below needs it.

## Checks on the real machines

Record each in the journal. Any failure: no result counts; stop and fix it.

- [x] `ssh nflpc` from the laptop with the key (2026-11-30)
- [x] SSH password login turned off (2026-11-30)
- [ ] `ssh nflpc` again, now that only keys are accepted
- [ ] `install`, then a 50 MB file sent and fetched with equal hashes
- [ ] After a restart with nobody logged in: a PyTorch CUDA job the agent
  started sees the GPU
- [ ] The deploy key pushes a `results/` branch and is refused on `main`
- [ ] The disconnect gate: a fake job, then a GPU job, each with the log window
  closed, the laptop's network off, and the laptop shut down, just after the
  start and again mid-run (12 runs). Every job ends done and published
- [ ] Power cut during a fake job: it reads `interrupted`, and the same `run`
  finishes it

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
