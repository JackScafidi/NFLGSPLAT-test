---
type: spec
status: accepted 2026-11-29; steps 1 to 4 built, the real-machine checks not run
date: 2026-11-29
---

# Remote runs: design

Run the pipeline from the laptop, process on the PC, get the results back on
the laptop. Built so far: steps 1 to 4
([journal](../../Journal/2026-11-30-remote-runs-built.md)). The [plan](../plans/2026-11-29-remote-runs.md)
lists the few places it differs from this design, and why.

"Owner" marks what the owner asked for or chose. Everything else is Claude's
proposal.

## Goal

- **Owner:** running the code on the laptop sends a command to the PC. All
  processing happens on the PC.
- **Owner:** the laptop sends the snapshot to the PC. The PC puts the results
  on GitHub, so the connection can be checked but is not needed while a job
  runs.
- **Owner:** the measurements and the render go in the public repository. Raw
  footage and data do not. No private repository.
- **Owner:** a job must survive the laptop disconnecting before any result
  from this setup counts.
- **Owner:** the clips and body data are on the laptop first. The owner works
  there, and everything a run needs is sent from the laptop to the PC.
- **Owner:** media and large files are transferred too.
- **Owner:** the PC is on an Amazon smart plug. Turning the plug on boots it
  and logs it in. The owner controls the plug by hand in the Alexa app.
- **Owner:** the laptop runs Windows. A Linux container is available but this
  design does not need it.
- **Owner:** code is edited on the laptop too, and reaches the PC as a
  snapshot sent with each run.

### Goals

- Every result says exactly which code made it, including uncommitted edits.
- Once a job has started, nothing in it depends on the laptop. Closing it,
  losing the network or turning it off does not stop or change the run.
- A result is never silently old: changed code never reuses output made by
  other code.

### Not goals

- A queue, several users, or a web page. One job runs at a time (one GPU).
- Cloud machines. Processing stays on this PC.
- Replacing `pipeline_play.sh` or finishing the runner's stage list.

### Must not happen

- Footage or data from a run on GitHub: clips, frames, diagnostic images, the
  footage field texture, a render drawn on it, tracks, poses, keypoints,
  cameras, identity, rosters, raw logs or pickles.
- The publishing key changing `main`.
- Secrets in a snapshot or in published results.
- A port open to the internet.
- Power cut on purpose while a job runs.

## What the code does today

Read on 2026-11-29. These facts shaped the design:

1. **Edited code does not re-run a finished stage.** A stage is skipped when
   its `.done_<stage>` marker exists.
2. **`--fresh` can return an old video.** It wipes the markers and several
   caches, but not `render_hifi/`, and `05k` skips every frame whose PNG
   exists (`05k_render_hifi.py:519`).
3. **Re-running one middle stage is not safe.** `cameras.npz` and
   `tracks.parquet` are rewritten in place, so `shift` run twice starts from
   cameras that are already shifted.
4. **Three paths still depend on the repo folder**: `08x`
   (`data/body_models`, which the settings layer missed),
   `pose/smplestx_infer.py` (`third_party/SMPLest-X`) and
   `render/timeline.py` (`data/models/facing_prior_bdb2023w01.pt`; its rule is
   off by default, and is skipped with a printed line when the file is
   missing). YOLO weights (`yolov8n`, `yolov8m`, `yolov8x`, `yolov8x-pose`)
   load from the working folder.
5. **The script finds clips beside the play folder**: `<parent of play-dir>/<clip>`.
6. **The stages need no window.** Only the labeling tools and the NFL download
   (a logged-in Chrome) do.
7. **The PC has no `local.yaml`, footage or pipeline environments yet.** A real
   run waits on those. Tailscale and the SSH server were installed on
   2026-11-29, with port 22 limited to Tailscale addresses.

8. **The render contains footage.** `05k` draws the field from
   `field_texture.npz`, which `05l` makes by warping footage frames onto the
   ground. Without that option `05k` draws a procedural field instead. Uniforms
   are synthetic by default.
9. **The PC's GitHub sign-in is in the Windows credential store.** A job
   started over a key-only SSH login may not be able to read it.

## Approaches

How edited code reaches the PC (**owner chose A**):

| | Trade-off |
| --- | --- |
| **A. Git snapshot per run** | Exact version for every result, and editing works with the PC off. Has to be built. |
| B. Edit on the PC over Remote-SSH | Almost nothing to build. The PC must be on to edit, and an edit can affect a running job. |
| C. Folder sync | Simple. A run can start half-synced, with no version recorded. |

How results stay separate (proposed: **one folder per run**):

| | Trade-off |
| --- | --- |
| **One folder per run** | Cannot mix code versions, so facts 1 to 3 cannot cause harm. Costs a full run and disk space after an edit. |
| One folder per play, with `--fresh` / `--redo <stage>` | Saves time. Unsafe because of facts 2 and 3. Claude's earlier sketch of the command showed this; it is withdrawn. |

How results get back (**owner chose GitHub**):

| | Trade-off |
| --- | --- |
| **This public repository, on result branches** | Results can be read with the PC off, in one place. Needs the file rules below, because a public upload cannot be fully taken back. |
| A separate public repository | Keeps the key away from the code. A second repository to look after. The results repository is a setting, so this stays a one-line change. |
| A private repository | The owner does not want one. |
| Direct copy to the laptop only | The PC must be on. Kept for everything that may not be public. |

When the runner's stages are declared, its content hashes make partial re-runs
safe, and this choice can be revisited.

## How it works

```text
laptop                                   PC
(owner turns the plug on in Alexa)       boots; sshd and Tailscale start
remote run play_001
  code snapshot          ── git push ─▶  <root>/code.git
  clips, large files     ── sftp ─────▶  <data_root>, <root>/files
  PC confirms every hash ◀── ssh ──────
  start, confirmed       ── ssh ──────▶  agent.py starts a detached job
  (laptop may disconnect from here on)
                                         job runs, pushes status
                         GitHub  ◀─────  results, when the job ends
remote status / fetch    ◀── GitHub      (works with the PC off)
remote down              ── ssh ──────▶  shuts Windows down
(owner turns the plug off in Alexa)
```

### Network and login

- Tailscale joins the two machines. No router port is opened.
- Windows OpenSSH Server on the PC, key login only, port 22 allowed only from
  the Tailscale network.
- The laptop connects to a pinned host key. A changed key stops the command.

### Parts

| Part | Where | Job |
| --- | --- | --- |
| `nfl_gsplat/remote/cli.py` | laptop | The `remote` command (`python -m nfl_gsplat.remote`) |
| `nfl_gsplat/remote/snapshot.py` | laptop | Makes and checks the snapshot |
| `nfl_gsplat/remote/agent.py` | copied to the PC | Starts, reports and stops jobs. Standard library only. |
| `remote.yaml` (gitignored) and `remote.example.yaml` | laptop | Host, user, PC root folder, results folder, results repository |

`remote install` copies `agent.py` to `<root>`. Every command compares its hash
with the laptop's and stops if they differ, pointing at `remote install`. The
laptop needs only Python, PyYAML, Git and the OpenSSH client.

### Snapshots

- Built with a temporary Git index: `read-tree HEAD`, `add -A`, `write-tree`,
  `commit-tree`. The owner's index, branch and files are untouched.
- Pushed to `refs/snapshots/<id>` in a bare repository on the PC. It never goes
  to GitHub.
- `.gitignore` applies to the snapshot. It carries code; media and large files
  travel beside it, so they do not swell Git's history:
  - Run inputs go to `<data_root>` (see Inputs).
  - Any other unignored file that is new or changed and is media or over 5 MB
    goes to `<root>/files/` by SHA-256. The agent puts it at the same path in
    the run checkout, and takes it out when the next job is set up.
  - Each is sent once, checked by hash, and recorded in `job.json`.
- Files that look like secrets stop the run: `.env*`, `kaggle.json`,
  `local.yaml`, `remote.yaml`, `*.pem`, `id_*`.
- An unchanged tree reuses its existing snapshot.

### Running a job

- **One run checkout** at `<root>/checkout`, switched to the snapshot with a
  detached checkout before each job. Claude's earlier message said one folder
  per snapshot. One is simpler and safe because only one job runs at a time,
  and downloaded weights stay put. Results still get one folder each.
- The PC's own development checkout is never touched.
- The agent passes machine settings as `NFLG_*` environment variables, read
  from `<root>/pc.yaml`. `NFLG_DIAG_DIR` points into the job folder.
- The run folder is `<data_root>/all22/<game>/<play>__<short snapshot>`. Its
  parent holds the clips, as fact 5 needs.
- The agent runs `scripts/pipeline_play.sh` with the installed Git Bash, and
  never passes `--fresh`.
- The job is started detached (`Win32_Process.Create`), so it does not end with
  the SSH session.
- `remote run` returns once the PC confirms the snapshot, the file hashes and a
  live job process. Following the log is optional (`remote logs -f`).
- `jobs/<id>/job.json` records the play, command, snapshot, changed files,
  state (`running`, `done`, `failed`, `interrupted`, `stopped`), times and exit
  code. It is written to a temporary file and renamed.
- A second job is refused while one runs. A job marked `running` whose process
  is gone (process id and start time both checked) becomes `interrupted`.

### Same code, changed code

| Situation | What `remote run` does |
| --- | --- |
| Same snapshot and play inputs, unfinished run | Resumes it |
| Same snapshot and play inputs, finished run | Says so and stops; `--again` makes a new folder |
| Changed code or inputs | New folder, full run |
| `--render-only-from <job>` | New folder holding that job's data without `render_hifi/`, `render_public/` and `.done_hifi`; only the two renders run. The record names both snapshots. |

`--render-only-from` refuses a job that has not finished its earlier stages. It
is for work on the render, where a full run would be wasted. Edits to earlier
stages have no effect in it, and the output says so.

### Inputs

The laptop holds the master copy of everything a run reads but Git does not
carry, in the same layout as the PC's `<data_root>`
([the checklist](../../Reference/play-1-inputs.md)): the clips, SMPL-X and
VPoser, SMPLest-X and its weights, the YOLO weights and the rosters.

- `remote run` compares the laptop's files with the PC's by SHA-256 and sends
  what is missing or different, straight to the PC. Large models are sent once.
  An interrupted transfer is resumed or restarted; a partial file never takes
  the final name.
- A missing input stops the run before it starts, and names the file.
- Nothing is deleted on either machine. A file on the PC that differs is kept
  under its hash, not overwritten, because an older job may have used it.
- The Python environments are not copied. They are built on the PC.
- Inputs never go through GitHub.

### Play files

One tracked file per play, `configs/plays/<play>.yaml`: game, both clip names,
line of scrimmage, and the options the script reads today (`RED`, `WHITE`,
`OFFENCE`, `KICKING`, and so on). Unknown keys stop the run. The job record
keeps the values and the clips' hashes.

### Results

**Public, on GitHub.** The agent publishes to this repository. Each job has its
own branch, `results/<job id>`, which shares no history with the code and is
never merged. CI does not run on it (`ci.yml` runs on `main` and its pull
requests). A branch holds only:

| File | Holds |
| --- | --- |
| `README.md` | State, stage, times, play id, base commit, how many files were edited, and whether the checks passed |
| `measures.json` | The 07l measures over the whole play, by named field: no per-player rows |
| `render.mp4` | The public render, 720p |

`README.md` is pushed when the job starts, after each stage and when the job
ends. The other two are pushed at the end.

Each run makes **both renders** (**owner**): the pipeline's own, on the
footage field, which stays on the PC; and the public one.

**The public render** is a second `05k` run, into `render_public/`, so that no
footage is drawn (fact 8):

- no `--field-texture`, so the field is procedural;
- `--appearance` names a folder that does not exist, so colours fitted from
  footage are never loaded;
- `--uniforms` on, and frames start from an empty folder.

It adds one render to each run. A comment in `pipeline_play.sh` puts the current
render at 45 minutes on the previous machine; it has not been timed on this PC.
The agent checks the command it ran and the render's own printed lines ("field
from footage" must not appear), then publishes the video without asking.

**Private, on the PC.** Everything else. `remote fetch --from-pc` copies the
render on the footage field (not its frames), the play data, diagnostics, log,
`job.json` and `changes.patch` (the uncommitted edits) while the PC is on.

Rules:

- The three names above are the whole publish list. Each is also checked by
  content: the Markdown and JSON are built by the agent from named fields, the
  MP4 must come from `render_public/`, and any machine path or email stops the
  push.
- The agent commits as a generic author, not as the owner.
- GitHub refuses files over 100 MB. A larger video stays on the PC, and the
  status page says so.
- The agent pushes with a deploy key (fact 9). It can write to the whole
  repository, so before it exists the owner adds a ruleset that lets changes
  into `main` only through a pull request, with deploy keys not on the bypass
  list. `main` had no protection on 2026-11-29. The agent refuses any ref
  outside `results/`.
- A failed push does not fail the job. The state says `done, not published`,
  and `remote publish <job>` retries it.
- `remote fetch` reads GitHub. Both kinds of fetch check hashes.
- Nothing on the PC is deleted automatically. The PC had 111 GB free on
  2026-11-29, so `status` shows free space and `run` refuses under 20 GB.

### Power

The plug is worked only through the Alexa app, so no command touches it, and
nothing can read how much power the PC draws.

- **On:** BIOS *Restore on AC/Power Loss* set to *Power On*. The PC boots when
  power returns, so a plug that is already on is switched off for about 10
  seconds first, and only if the PC is off. `remote up` waits for SSH.
- **Off:** `remote down` refuses while a job runs or a result is unpublished,
  shuts Windows down and waits until the PC stops answering. It then tells the
  owner to give Windows another minute before switching the plug off.
- `remote run --shutdown-after` shuts the PC down once the results are
  published. If publishing fails, the PC stays on.
- Keep the plug out of Alexa groups and "turn everything off" routines.
- **Auto-login** stays off if GPU work runs without a login (step 0). If it
  does not, the job is started in the logged-in session by a scheduled task.
  Then anyone who can switch the plug on gets a logged-in PC.

## Commands

| Command | Does |
| --- | --- |
| `remote install` | Sets up `<root>` and copies the agent |
| `remote up`, `remote down` | Wait for the PC; shut Windows down |
| `remote run <play>` | Snapshot, send, confirm, start |
| `remote status`, `remote logs [job]` | What is running, from the PC or else GitHub; its log |
| `remote fetch [job]`, `remote publish [job]`, `remote stop` | Get results; publish or retry; stop the running job |

Ctrl-C while following a log stops following, not the job.

## Testing

- **In CI, on both systems, with fake jobs:** snapshot contents, large files and
  secret refusals; the publish list, content checks and
  ref check;
  the owner's index and branch unchanged; the same-code and changed-code table;
  one job at a time; `interrupted` detection; agent hash mismatch; fetch
  checking; `down` refusing while a job runs or a result is unpublished.
- **Disconnect gate, on the real machines.** No result counts until all pass:
  a job runs to the end and publishes after (a) its log window is closed, (b)
  the laptop's network is turned off, and (c) the laptop is shut down, each
  just after the job starts and again mid-run. Against a run that stayed
  connected, the fake job's outputs match by hash and the GPU job's within the
  spread of two connected runs (GPU work may not repeat exactly).
- **Also on the real machines:** GPU work runs with nobody logged in; a
  power-off mid-job resumes.
- **Once play 1 runs:** a remote run and a local run of the same snapshot give
  the same measures (07l).

## Order of work

0. **Owner sets up** BIOS, Tailscale, SSH and keys, then the `main` ruleset and,
   after it, the deploy key. Then three checks decide the open parts: a short
   PyTorch CUDA job over SSH after a boot with no login, a detached job that
   outlives its SSH session, and the deploy key: a push to `results/` works and
   a push to `main` is refused.
1. Fix fact 4: the three paths use settings, with a new `third_party` setting.
   YOLO weights stay in the run checkout, where Git ignores `*.pt`.
2. Snapshots, large files and play files, with tests.
3. The agent and `run`, `status`, `logs`, `stop`, `up`, `down`, with a fake job.
4. Publishing and `fetch`, tested against a local bare repository.
5. The disconnect gate, with a fake job and then the GPU job.
6. `--render-only-from`, after checking that the render writes only
   `render_hifi/` and its diagnostics, and that an unchanged re-render gives
   the same frames.
7. A real play, once the environments and play 1's inputs are on the PC.

Steps 1 to 4 do not need step 0 to start, or footage.

## Left to the builder

File and class names inside `nfl_gsplat/remote/`, log wording, polling
intervals and how the laptop calls `sftp`.

## Questions, answered by the owner on 2026-11-29

1. **May the render on the footage field go on GitHub?** No.
2. **What may be public?** The measurements and the render. Claude reads that
   as the footage-free render above, given answer 1.
3. **Which repository?** "The public repo", with no private one. Claude reads
   that as this repository.
4. **Does publishing the render fit the licences?** The owner judged that it is
   fine.

5. **One render or both?** Both. The drawn-field render goes on GitHub, and the
   footage-field render stays on the PC.

## Related

- **Concepts:** [Play data](../../Concepts/play-data.md),
  [Render and viewer](../../Concepts/render-and-viewer.md)
- **Decisions:** [0014: One settings layer](../../Decisions/0014-machine-settings-layer.md),
  [0016: One NumPy 2 environment](../../Decisions/0016-one-numpy-2-environment.md),
  [0017: Archive the SLURM path](../../Decisions/0017-archive-the-slurm-path.md)
- **Spec:** [Pipeline runner](2026-11-25-pipeline-runner-design.md)
- **Reference:** [Play 1's inputs](../../Reference/play-1-inputs.md)
