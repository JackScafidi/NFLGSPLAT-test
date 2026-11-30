# Remote Runs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m nfl_gsplat.remote run <play>` on the laptop runs that play on the PC with the laptop's exact code, survives the laptop leaving, and publishes a footage-free render and the measures to GitHub.

**Architecture:** The laptop side (`nfl_gsplat/remote/`) builds a Git snapshot and an input list, and talks to the PC through one small transport (run a command, put a file, get a file). The PC side (`nfl_gsplat/remote/pc/`) is standard library only, shipped as one file, `agent.pyz`; it keeps jobs on disk and starts a detached worker that runs the pipeline, makes the public render and publishes. Tests use a transport that runs the real agent in a temporary folder, with a fake pipeline.

**Tech Stack:** Python 3.11, PyYAML (laptop only), Git, Windows OpenSSH (`ssh`, `scp`), Git Bash on the PC, pytest.

**Spec:** [Remote runs: design](../specs/2026-11-29-remote-runs-design.md). Covers its steps 1 to 5. Step 6 (`--render-only-from`) and step 7 (a real play) get their own plan once play 1 has run here.

## Global Constraints

- Never commit footage, frames or diagnostic images. Test media is generated in `tmp_path`.
- Never print or store a password, token or private key. `remote.yaml` and `pc.json` hold paths and names only.
- Published files are exactly `README.md`, `measures.json`, `render.mp4`, on refs matching `results/<job id>`. Nothing else, ever.
- The laptop needs only Python, PyYAML, Git and the OpenSSH client. `nfl_gsplat/remote/pc/` imports only the standard library and itself.
- Never pass `--fresh`. Never touch the owner's index, branch, working files or the PC's development checkout.
- Fail loudly: every refusal raises `SetupError` (laptop) or returns `{"ok": false, "error": ...}` (agent), names the file or setting, and says the fix.
- Settings use `nfl_gsplat/settings.py` (decision 0014): no machine path in code.
- All tests pass on Windows and Linux, unmarked (they run in CI): `pytest -m "not gpu and not slow and not real_video" -n 4`, and `ruff check nfl_gsplat tests scripts` (0.16.2).
- Commit only when the owner has said to commit this work, on a branch, never pushing unasked. Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Where this plan differs from the spec

| Spec | Plan | Why |
| --- | --- | --- |
| `git push` of the snapshot to the PC | A `git bundle` file sent with `scp`, fetched by the agent | Git quotes the remote path with `'`, which Windows' default SSH shell does not strip. The snapshot still lands at `refs/snapshots/<sha>`. |
| Process id and start time show a live job | The worker holds an OS file lock | The system releases it however the process dies, and ids cannot be reused against it. |
| `<root>/pc.yaml`, `agent.py` | `<root>/pc.json`, `agent.pyz` | Both are read or run with the standard library alone. |
| Run folder `<play>__<short snapshot>` | `<play>__<snap7>-<key4>` | Changed inputs with unchanged code need a new folder too. |

## Review Focus

1. **Laptop drops mid-upload.** A partial bundle, clip or model must never be used; the next `run` sends it again (Task 5).
2. **PC loses power mid-job.** On the next boot the job reads `interrupted`, and the same `run` resumes in the same folder (Task 6).
3. **A path or email inside an otherwise allowed file** (for example in a failure message on the status page) must stop the push (Task 8).
4. **Publishing fails while the job succeeds** (no network, key refused): the job is `done, not published`, `--shutdown-after` does not shut down, and `publish` retries (Task 8).
5. **Two `run` commands close together**, or a second while a job runs: exactly one starts (Task 6).

## Files

| File | Responsibility |
| --- | --- |
| `nfl_gsplat/settings.py` (modify) | New `third_party` setting |
| `scripts/08x_play_end.py`, `nfl_gsplat/pose/smplestx_infer.py`, `nfl_gsplat/render/{timeline,play_timeline}.py` (modify) | Use settings for their paths |
| `nfl_gsplat/remote/config.py` | `remote.yaml` and play files |
| `nfl_gsplat/remote/snapshot.py` | Snapshot commit, refusals, attachments, bundle |
| `nfl_gsplat/remote/inputs.py` | What a run reads; laptop hashes |
| `nfl_gsplat/remote/transport.py` | `SshTransport`; building `agent.pyz` |
| `nfl_gsplat/remote/cli.py`, `__init__.py`, `__main__.py` | The commands |
| `nfl_gsplat/remote/pc/{__init__,__main__,agent}.py` | JSON command dispatch |
| `nfl_gsplat/remote/pc/store.py` | Folders, jobs, locks, hash cache, receiving files |
| `nfl_gsplat/remote/pc/launch.py` | Start a detached process; stop a process tree |
| `nfl_gsplat/remote/pc/worker.py` | One job from checkout to publish |
| `nfl_gsplat/remote/pc/results.py` | Public measures, status page, content checks |
| `nfl_gsplat/remote/pc/publish.py` | Build and push a `results/` branch |
| `configs/plays/bal-at-kc-2024-wk1-play-001.yaml`, `configs/remote_inputs.yaml`, `remote.example.yaml` | Play 1, the input list, the laptop example |
| `tests/remote_fakes.py`, `tests/test_remote_*.py` | Fakes and tests |

---

### Task 1: The three repo-folder paths use settings

**Files:**
- Modify: `nfl_gsplat/settings.py`, `local.example.yaml`, `scripts/08x_play_end.py:162`, `nfl_gsplat/pose/smplestx_infer.py:75`, `nfl_gsplat/render/timeline.py:1165`, `nfl_gsplat/render/play_timeline.py:499`
- Test: `tests/test_settings.py`

**Interfaces:**
- Produces: `Settings.third_party: Path` (env `NFLG_THIRD_PARTY`, default `REPO_ROOT / "third_party"`); `timeline.PRIOR_MODEL = "models/facing_prior_bdb2023w01.pt"`, taken from `settings.get().data_root`.

- [ ] **Step 1: Write the failing tests**

```python
def test_third_party_defaults_to_the_repo_and_can_be_moved(tmp_path):
    assert _load(tmp_path).third_party == REPO / "third_party"
    assert _load(tmp_path, NFLG_THIRD_PARTY=str(tmp_path / "tp")).third_party == tmp_path / "tp"


def test_smplestx_and_08x_follow_the_settings_not_the_working_folder(tmp_path):
    env = {**os.environ, "NFLG_THIRD_PARTY": str(tmp_path / "tp"), "NFLG_BODY_MODELS": str(tmp_path / "bm"),
           "PYTHONPATH": str(REPO)}
    out = subprocess.run([sys.executable, "-c",
        "from nfl_gsplat.pose.smplestx_infer import SMPLestXConfig as C; print(C().repo_dir.as_posix())"],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=True).stdout.strip()
    assert out == (tmp_path / "tp" / "SMPLest-X").as_posix()
    src = (REPO / "scripts" / "08x_play_end.py").read_text(encoding="utf-8")
    assert "settings.get().body_models" in src and 'Path("data/body_models")' not in src
```

- [ ] **Step 2: Run them:** `pytest tests/test_settings.py -q`. Expected: 2 failed (`third_party`).
- [ ] **Step 3: Implement.** Add `third_party` to `ENV`, `Settings`, `load` and `local.example.yaml`. `SMPLestXConfig.repo_dir` becomes `field(default_factory=lambda: settings.get().third_party / "SMPLest-X")`. In `08x`, import `settings` after the `sys.path` line. `play_timeline` joins `settings.get().data_root / tlm.PRIOR_MODEL`; the rule stays off and still prints when the file is missing.
- [ ] **Step 4: Run** `pytest tests/test_settings.py -q` (all pass), then the full CPU suite and ruff.
- [ ] **Step 5: Commit** `settings: third_party, and the last repo-folder paths`.

---

### Task 2: Laptop config and play files

**Files:**
- Create: `nfl_gsplat/remote/__init__.py`, `nfl_gsplat/remote/config.py`, `remote.example.yaml`, `configs/plays/bal-at-kc-2024-wk1-play-001.yaml`
- Modify: `.gitignore` (add `remote.yaml`)
- Test: `tests/test_remote_config.py`

**Interfaces:**
- Produces:
  - `RemoteConfig(host: str, pc_root: str, pc_python: str, results_dir: Path, results_url: str)`; `load_remote(path: Path = REPO_ROOT / "remote.yaml") -> RemoteConfig`
  - `Play(name: str, game: str, play: str, sideline: str, endzone: str, los_yards: float, from_paint: bool, options: dict[str, str])`; `load_play(name: str, folder: Path = REPO_ROOT / "configs" / "plays") -> Play`; `Play.as_dict() -> dict`
  - `PLAY_OPTIONS`, a frozenset: `RED WHITE OFFENCE SEED_FROM GRID_PX KICKING ENDZONE_WEIGHT ONE_VIEW ENDZONE_TRACK CUT_TO_FRAME PAIR_ADDITIONS_ONLY FUSE FIT REFIT_EZ RENDER_ABS GAIT LIVE_LO END_LIVE`

Play 1: game `bal_at_kc_2024_wk1`, play `play_001`, clips `001_Sideline_KC_2-20_BLT_24.mp4` and `002_Endzone_KC_2-20_BLT_24.mp4`, `los_yards: 24`, `from_paint: true`, options `RED: KC`, `WHITE: BAL`.

- [ ] **Step 1: Write the failing tests**

```python
def test_play_1_loads():
    p = load_play("bal-at-kc-2024-wk1-play-001")
    assert (p.game, p.play, p.los_yards, p.from_paint) == ("bal_at_kc_2024_wk1", "play_001", 24, True)
    assert p.options == {"RED": "KC", "WHITE": "BAL"}

@pytest.mark.parametrize("line", ["typo_key: 1", "options: {NFLG_DATA_ROOT: x}"])
def test_unknown_play_keys_and_options_stop(tmp_path, line): ...   # SetupError naming the key
@pytest.mark.parametrize("bad", ["../x", "a/b.mp4", "C:/x.mp4"])
def test_names_in_a_play_file_cannot_leave_their_folder(tmp_path, bad): ...   # SetupError for game, play and clips
def test_missing_remote_yaml_points_at_the_example(tmp_path): ...   # message contains "remote.example.yaml"
def test_pc_paths_with_spaces_are_refused(tmp_path): ...   # pc_root or pc_python with a space: SetupError
def test_remote_yaml_is_ignored_by_git(): ...   # git check-ignore -q remote.yaml exits 0
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement** with `yaml.safe_load`; every key is required except `from_paint` (false) and `options` (empty). Option values become strings. `game` and `play` match `[A-Za-z0-9_-]+`; clip names have no separator or drive.
- [ ] **Step 4: Run** `pytest tests/test_remote_config.py -q`. Expected: all pass.
- [ ] **Step 5: Commit** `remote: config and play files`.

---

### Task 3: Snapshots

**Files:**
- Create: `nfl_gsplat/remote/snapshot.py`
- Test: `tests/test_remote_snapshot.py`

**Interfaces:**
- Produces:
  - `Snapshot(sha: str, base: str, changed: tuple[str, ...], attachments: tuple[Attachment, ...])`, `Attachment(path: str, sha256: str, size: int)` (repo-relative POSIX paths)
  - `make(repo: Path) -> Snapshot`; `bundle(repo: Path, snap: Snapshot, out: Path) -> None`; `patch(repo: Path, snap: Snapshot) -> str`
  - `MEDIA = {".mp4", ".mov", ".png", ".jpg", ".jpeg", ".npz", ".gif"}`, `MAX_BYTES = 5 * 1024 * 1024`, `SECRETS = (".env*", "kaggle.json", "local.yaml", "remote.yaml", "*.pem", "id_*")`

- [ ] **Step 1: Write the failing tests** (each builds a small Git repo in `tmp_path`)

```python
def test_snapshot_holds_uncommitted_new_and_deleted_files(repo): ...   # git show <sha>:file for each; deleted path absent
def test_owner_index_branch_and_files_are_untouched(repo):
    before = state(repo)          # HEAD, branch, `git status --porcelain=v2`, sha256 of .git/index, file bytes
    make(repo)
    assert state(repo) == before
def test_an_unchanged_tree_gives_the_same_snapshot(repo):
    assert make(repo).sha == make(repo).sha
def test_a_clean_tree_is_the_head_commits_tree(repo): ...   # tree of sha == HEAD^{tree}, changed == ()
def test_ignored_files_stay_out(repo): ...
@pytest.mark.parametrize("name", [".env", ".env.local", "sub/kaggle.json", "key.pem", "id_ed25519", "Remote.YAML"])
def test_files_that_look_like_secrets_stop_the_run(repo, name): ...   # SetupError names the file; matched case-insensitively
def test_media_and_large_files_travel_beside_the_snapshot(repo): ...   # in attachments with sha256 and size; not in the tree
def test_a_changed_tracked_image_keeps_its_old_version_in_the_tree(repo): ...   # tree has HEAD's blob, attachment has the new bytes
def test_bundle_gives_the_snapshot_to_an_empty_bare_repo(repo, tmp_path): ...   # fetch refs/snapshots/<sha>; cat-file -t is commit
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement** `make`: temporary `GIT_INDEX_FILE`; `read-tree HEAD`; `add -A`; `diff-index --cached --raw -z HEAD` for changed paths; check secrets on added or modified paths; for media or large ones, `update-index` back to HEAD's entry (or `--force-remove` if new); `write-tree`; `commit-tree -p HEAD` with author and committer `nflg-snapshot <snapshot@nflg.invalid>` and both dates set to HEAD's commit date, so the same tree gives the same sha. Keep it alive with `update-ref refs/snapshots/<sha>`. Never override the repo's line-ending settings.
- [ ] **Step 4: Run** `pytest tests/test_remote_snapshot.py -q`. Expected: all pass.
- [ ] **Step 5: Commit** `remote: code snapshots`.

---

### Task 4: The agent, its folders, locks and transport

**Files:**
- Create: `nfl_gsplat/remote/pc/{__init__,__main__,agent,store}.py`, `nfl_gsplat/remote/transport.py`, `tests/remote_fakes.py`
- Test: `tests/test_remote_agent.py`

**Interfaces:**
- Produces:
  - Agent call: `python <root>/agent.pyz <command>`, JSON on stdin, one JSON object as the last stdout line: `{"ok": true, ...}` exit 0, or `{"ok": false, "error": str}` exit 1.
  - `store.Store(root: Path)` with `.settings` (pc.json), `.jobs()`, `.read_job(id) -> dict`, `.write_job(dict)` (temporary file, then `os.replace`), `.lock(name) -> context manager` raising `Busy`, `.is_locked(name) -> bool`
  - `pc.json` keys: `data_root, third_party, python_nflgsplat, python_smplx, bash, git, results_url, deploy_key` (may be null), `min_free_gb` (20), `shutdown_cmd` (`["shutdown", "/s", "/t", "5"]`)
  - Job states: `running, done, failed, interrupted, stopped`
  - `transport.Transport` protocol: `call(command: str, payload: dict | None = None) -> dict`, `put(local: Path, remote: str)`, `get(remote: str, local: Path)` (remote paths are relative to the PC root); `SshTransport(cfg: RemoteConfig)`; `build_agent(out: Path) -> str` (returns the version); `agent_version() -> str`
  - Fakes: `LocalTransport(root: Path)` runs the built `agent.pyz` with `sys.executable`; `fake_pc(tmp_path) -> Store` writes a valid `pc.json`

- [ ] **Step 1: Write the failing tests**

```python
def test_pc_code_imports_only_the_standard_library(): ...   # ast walk of pc/*.py against sys.stdlib_module_names and relative imports
def test_agent_version_depends_on_content_not_time(tmp_path): ...   # build twice with touched mtimes: equal; edit one byte of a copy: different
def test_hello_reports_version_root_and_free_space(pc): ...
def test_an_unknown_command_fails_with_json_not_a_traceback(pc): ...
def test_a_bad_pc_json_names_the_key(pc): ...
def test_a_lock_is_released_when_its_process_is_killed(tmp_path): ...   # child takes the lock, kill it, is_locked becomes False
def test_job_files_are_replaced_whole(pc): ...   # a write that raises midway leaves the old job.json readable
@pytest.mark.parametrize("remote", ["../x", "/etc/x", "C:/x", "a/../../x"])
def test_paths_outside_the_root_are_refused(pc, remote): ...
def test_an_agent_that_differs_from_the_laptops_is_refused(pc): ...   # SetupError containing "remote install"
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement.** Locks: `msvcrt.locking` on Windows, `fcntl.flock` elsewhere, on `<root>/locks/<name>`. `build_agent` writes a zip with fixed timestamps: `__main__.py` importing package `nflg_pc`, plus `pc/*.py` as `nflg_pc/`, plus `VERSION` (SHA-256 of names and bytes, newlines normalised). `SshTransport` uses `ssh -o BatchMode=yes -o ConnectTimeout=10 <host>` and `scp -B` to `<host>:<pc_root>/<remote>`; a missing host key or refused key raises `SetupError` saying to run `ssh <host>` once by hand.
- [ ] **Step 4: Run** `pytest tests/test_remote_agent.py -q`. Expected: all pass.
- [ ] **Step 5: Commit** `remote: the PC agent and its transport`.

---

### Task 5: Inputs and sending files

**Files:**
- Create: `nfl_gsplat/remote/inputs.py`, `configs/remote_inputs.yaml`
- Modify: `nfl_gsplat/remote/pc/{agent,store}.py`
- Test: `tests/test_remote_inputs.py`

**Interfaces:**
- Consumes: `Play`, `Snapshot`, `Transport`, `Store`.
- Produces:
  - `Item(root: str, path: str, sha256: str, size: int)`, `root` one of `data_root`, `third_party`, `checkout`, `files`
  - `collect(play: Play, snap: Snapshot, settings: Settings, repo: Path, listing: Path = ..., cache: Path = ...) -> list[Item]`
  - `send(t: Transport, items: list[Item], open_local: Callable[[Item], Path]) -> int` (files sent); `send_bundle(t, repo, snap)`
  - Agent commands: `missing {items} -> {items}`; `accept {upload, item}`; `accept_bundle {upload, sha, sha256}`

`configs/remote_inputs.yaml` (globs; `required` stops the run when nothing matches): `data_root: body_models/smplx/*.npz` (required), `body_models/vposer/V02_05/**` (required), `rosters/**` (required), `models/**` (optional), `third_party: SMPLest-X/**` without `.git` (required), `checkout: yolov8*.pt` (optional). Both clips of the play come from `data_root: all22/<game>/` (required).

- [ ] **Step 1: Write the failing tests**

```python
def test_missing_required_inputs_are_all_named_before_anything_is_sent(tmp_path): ...
def test_only_missing_or_different_files_are_sent(pc, tmp_path): ...   # second send returns 0
def test_a_partial_upload_never_takes_the_final_name(pc, tmp_path): ...   # truncated upload: accept fails, final path absent; the next send succeeds
def test_a_different_file_on_the_pc_is_kept(pc, tmp_path): ...   # old bytes at <root>/replaced/<sha256>/<name>
def test_attachments_are_stored_by_hash(pc, tmp_path): ...   # <root>/files/<sha256>
def test_a_bundle_with_the_wrong_hash_is_refused(pc, tmp_path): ...
def test_hashes_are_cached_by_size_and_mtime(tmp_path, monkeypatch): ...   # the second collect reads no file
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement.** Uploads go to `<root>/incoming/<uuid>.part`; `accept` hashes, then `os.replace`s into place. `accept_bundle` runs `git bundle verify` and fetches into `<root>/code.git` at `refs/snapshots/<sha>`.
- [ ] **Step 4: Run** `pytest tests/test_remote_inputs.py -q`. Expected: all pass.
- [ ] **Step 5: Commit** `remote: send inputs and snapshots`.

---

### Task 6: Jobs that outlive the connection

**Files:**
- Create: `nfl_gsplat/remote/pc/launch.py`, `nfl_gsplat/remote/pc/worker.py`
- Modify: `nfl_gsplat/remote/pc/{agent,store}.py`, `tests/remote_fakes.py` (a fake pipeline repo)
- Test: `tests/test_remote_jobs.py`

**Interfaces:**
- Consumes: `Store`, `Item`, `Snapshot`.
- Produces:
  - `launch.start(argv: list[str]) -> None` (Windows: `Win32_Process.Create` through PowerShell's `Invoke-CimMethod`; elsewhere `Popen(start_new_session=True)`); `launch.kill_tree(pid: int)`
  - Agent: `start {play, snapshot, base, changed, inputs, attachments, patch, again, shutdown_after} -> {job, resumed}`; `status -> {jobs, free_gb}`; `log {job, offset} -> {text, offset}`; `stop {job}`
  - `worker.run(store: Store, job_id: str) -> None`; `worker.PIPELINE = "scripts/pipeline_play.sh"`
  - Job id `YYYYMMDD-HHMMSS-<snap7>` (UTC); run folder `<data_root>/all22/<game>/<play>__<snap7>-<key4>`, `key4` from the SHA-256 of the snapshot, play dict and input hashes as sorted JSON; `-2`, `-3` with `again`
  - Fake pipeline: a Git repo whose `pipeline_play.sh` writes `.done_<stage>` markers, a diagnostics JSON and `render_hifi/play.mp4`, sleeps or fails by option, and records its environment

- [ ] **Step 1: Write the failing tests**

```python
def test_a_job_runs_the_snapshots_code_with_the_pc_settings(pc, t): ...   # the recorded env has all NFLG_* keys; NFLG_DIAG_DIR is jobs/<id>/diag
def test_the_job_outlives_the_process_that_started_it(pc, t): ...   # kill the caller's process tree after start; the job still ends "done"
def test_start_returns_only_once_the_worker_is_live(pc, t): ...
def test_only_one_job_runs(pc, t): ...   # second start: error names the running job; two simultaneous starts: exactly one ok
def test_a_killed_worker_reads_interrupted_and_the_same_run_resumes(pc, t): ...   # same folder; finished stages not run again
def test_same_code_finished_stops_unless_again(pc, t): ...
def test_changed_code_or_inputs_get_a_new_folder(pc, t): ...
def test_fresh_is_never_passed(pc, t): ...
def test_stop_ends_the_whole_tree(pc, t): ...   # state "stopped"; the pipeline's child is gone
def test_a_failing_stage_ends_failed_with_its_log(pc, t): ...
def test_attachments_are_placed_then_removed_for_the_next_job(pc, t): ...
def test_weights_in_the_checkout_survive_a_code_change(pc, t): ...   # an ignored yolov8m.pt is still there
def test_low_disk_space_refuses_to_start(pc, t): ...
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement.** `start` takes the `start` lock, checks the `gpu` lock, writes the job, launches `python agent.pyz worker <id>`, and waits up to 30 s for state `running` with the `gpu` lock held. The worker holds `gpu` for its whole life; removes the last job's attachments; `git checkout --detach --force <sha>` then `git clean -fd` (no `-x`) in `<root>/checkout`; places attachments; runs the script with `bash` from `pc.json`, `--from-paint` when the play says so, output to `jobs/<id>/log.txt`. Every second it looks for new `.done_*` markers (the current stage) and `jobs/<id>/stop`. Reading a `running` job whose `gpu` lock is free rewrites it as `interrupted`.
- [ ] **Step 4: Run** `pytest tests/test_remote_jobs.py -q -n 4`. Expected: all pass, on Windows here and on Linux in CI.
- [ ] **Step 5: Commit** `remote: detached jobs`.

---

### Task 7: The public render and the public measures

**Files:**
- Create: `nfl_gsplat/remote/pc/results.py`
- Modify: `nfl_gsplat/remote/pc/worker.py`, `tests/remote_fakes.py`
- Test: `tests/test_remote_results.py`

**Interfaces:**
- Produces:
  - `results.render_command(python: str, run: Path, options: dict) -> list[str]`; `results.check_render(argv: list[str], log: str) -> None` (raises `Unsafe`)
  - `results.public_measures(report: dict | None) -> dict`; `results.status_page(job: dict) -> str`; `results.parse_status(text: str) -> dict`; `results.check_text(text: str) -> None` (raises `Unsafe`)

- [ ] **Step 1: Write the failing tests**

```python
def test_public_render_command(tmp_path):
    cmd = render_command("py", tmp_path, {})
    assert "--field-texture" not in cmd and "--no-resume" in cmd and "--uniforms" in cmd and "--gait" in cmd
    assert cmd[cmd.index("--out-dir") + 1] == str(tmp_path / "render_public")
    assert not Path(cmd[cmd.index("--appearance") + 1]).exists()
    assert "--gait" not in render_command("py", tmp_path, {"GAIT": "0"})
def test_a_footage_field_in_the_command_or_log_is_unsafe(): ...   # "--field-texture" in argv; "field from footage" in the log
def test_an_existing_appearance_folder_is_unsafe(tmp_path): ...
def test_measures_keep_only_named_whole_play_fields(): ...   # a report with "worst", "worst_live", "play" and an unknown key: none survive
def test_a_missing_report_says_so(): assert public_measures(None) == {"missing": True}
def test_status_page_round_trips(): ...   # parse_status(status_page(job)) has state, stage, play, base, edited_files, hashes
@pytest.mark.parametrize("bad", [r"C:\Users\x", "C:/nflg/a", "/home/x/a", "a@b.com"])
def test_paths_and_emails_are_unsafe(bad): ...
def test_the_worker_makes_both_renders_and_a_720p_copy(pc, t): ...   # render_hifi and render_public exist; public_720.mp4 beside the job
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement.** The command is the script's own `hifi` call (`--play-dir`, `--uniforms --numbers --helmets --follow --eye-offset 2 -26 10 --fov 50`, `--gait` unless `GAIT=0`) with the changes above and `--appearance <run>/no_appearance`. Encode with the script's ffmpeg line (`scale=1280:720`, libx264, crf 20, preset medium, yuv420p), plus `-map_metadata -1`. Measures kept: `ids_drawn`, `body_frames`; `hops.{full,live}`; `steps.{full,live}_{over_step,over_hard,handover}`; `root_jitter.{full,live}.{p50,p90,p99}`; `census.{live,full}`; `skating.{n,ratio_p50,planted}`; `joint_limits.{n,hyperextended,off_axis}`; `joints.ids`, `joints.{jitter,speed}.{p50,p90,p99}`. Numbers only: any other type is dropped, and NaN becomes null. The status page is a list of `- key: value` lines under a title; a failure shows the stage name, never the log text.
- [ ] **Step 4: Run** `pytest tests/test_remote_results.py -q`. Expected: all pass.
- [ ] **Step 5: Commit** `remote: the footage-free render and public measures`.

---

### Task 8: Publishing

**Files:**
- Create: `nfl_gsplat/remote/pc/publish.py`
- Modify: `nfl_gsplat/remote/pc/{worker,agent}.py`
- Test: `tests/test_remote_publish.py`

**Interfaces:**
- Consumes: `results.*`, `Store`.
- Produces: `publish.push(store: Store, job: dict, files: dict[str, bytes | Path]) -> str` (commit sha); `publish.ALLOWED = ("README.md", "measures.json", "render.mp4")`; `publish.REF = r"^refs/heads/results/\d{8}-\d{6}-[0-9a-f]{7}$"`; `publish.MAX = 100 * 1000 * 1000`; agent `publish {job}`; job keys `published: bool`, `publish_error: str | None`

- [ ] **Step 1: Write the failing tests** (the results repository is a local bare repo)

```python
def test_a_branch_holds_exactly_the_allowed_files_and_shares_no_history(pc, bare): ...   # root commit has no parent; tree names == ALLOWED
@pytest.mark.parametrize("name", ["log.txt", "field_texture.npz", "frames/0001.png", "../README.md", "Render.mp4"])
def test_any_other_name_is_refused(pc, bare, name): ...   # nothing is pushed
def test_any_other_ref_is_refused(pc, bare): ...   # "main", "results/x", "results/../main"
def test_an_mp4_from_anywhere_but_this_jobs_public_render_is_refused(pc, bare): ...   # render_hifi/play.mp4; a .npz renamed to .mp4
def test_unsafe_text_stops_the_push_and_says_why(pc, bare): ...   # an email in the page: no new commit; publish_error is set
def test_the_author_is_generic(pc, bare): ...   # "nflg-agent <agent@nflg.invalid>" for author and committer
def test_status_updates_move_the_branch_forward(pc, bare): ...   # start, each stage, end: each commit's parent is the last; never forced
def test_a_video_over_the_limit_stays_and_the_page_says_so(pc, bare, monkeypatch): ...
def test_a_failed_push_leaves_the_job_done_not_published_and_retry_works(pc, bare): ...
def test_shutdown_after_waits_for_a_successful_publish(pc, bare): ...   # shutdown_cmd replaced by one that writes a file
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement** with plumbing in a bare `<root>/publish.git` (`hash-object -w`, `mktree`, `commit-tree`, `push <url> <sha>:<ref>` without force). For SSH URLs set `GIT_SSH_COMMAND` to `ssh -i <deploy_key> -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=<root>/known_hosts`. An MP4 must have `ftyp` at byte 4 and be this job's `public_720.mp4`. A status push that fails is recorded and tried again at the next stage.
- [ ] **Step 4: Run** `pytest tests/test_remote_publish.py -q`. Expected: all pass.
- [ ] **Step 5: Commit** `remote: publish results`.

---

### Task 9: The commands

**Files:**
- Create: `nfl_gsplat/remote/cli.py`, `nfl_gsplat/remote/__main__.py`
- Modify: `nfl_gsplat/remote/pc/agent.py` (`manifest`, `shutdown`)
- Test: `tests/test_remote_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `cli.main(argv: list[str] | None = None, *, transport: Transport | None = None, config: RemoteConfig | None = None) -> int`; commands `install`, `up`, `down`, `run <play> [--again] [--shutdown-after]`, `status`, `logs [job] [-f]`, `fetch [job] [--from-pc]`, `publish [job]`, `stop`; agent `manifest {job} -> {files: [{path, sha256, size}]}`, `shutdown {}`

- [ ] **Step 1: Write the failing tests**

```python
def test_run_sends_confirms_and_starts(pc, t, capsys): ...   # output shows the snapshot, the edited file count, the hashes confirmed, the job id
def test_run_stops_before_starting_when_the_pc_has_different_hashes(pc, t): ...
def test_status_and_fetch_work_from_github_with_the_pc_off(pc, bare): ...   # a transport that always fails
def test_fetch_checks_hashes_and_keeps_no_partial_file(pc, bare): ...
def test_fetch_from_pc_brings_the_footage_render_and_data_but_no_frames(pc, t): ...   # render_hifi/play.mp4, parquet, npz, log, job.json, changes.patch; no frame_*.png
def test_down_refuses_while_a_job_runs_or_a_result_is_unpublished(pc, t): ...
def test_down_tells_you_to_wait_before_using_the_plug(pc, t, capsys): ...   # "another minute"
def test_up_waits_and_gives_up_with_the_next_thing_to_check(capsys): ...   # a transport that fails 3 times then works; one that never works
def test_install_refuses_while_a_job_runs_and_keeps_an_existing_pc_json(pc, t): ...
def test_ctrl_c_in_logs_leaves_the_job_running(pc, t): ...
def test_every_error_is_one_line_with_a_fix_not_a_traceback(capsys): ...
```

- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement** with `argparse`. Results go to `<results_dir>/<play>__<snap7>/`. From GitHub: `git ls-remote` and `git fetch <url> +refs/heads/results/*:refs/remote-results/*` into a bare repo under `<results_dir>/.git-results`, never the owner's repository. `manifest` lists the run folder without `render_hifi/frame_*`, `render_public/frame_*` and the clips.
- [ ] **Step 4: Run** `pytest tests/test_remote_*.py -q -n 4`. Expected: all pass.
- [ ] **Step 5: Run the full CPU suite and ruff.** Expected: no failures; the count rises by the new tests.
- [ ] **Step 6: Commit** `remote: the command`.

---

### Task 10: Notes and the real-machine gate

**Files:**
- Create: `docs/Reference/remote-runs.md` (setup, commands, what is public), a journal note
- Modify: `CLAUDE.md` (layout line, `remote.yaml`), `docs/Concepts/{play-data,render-and-viewer}.md`, `docs/Reference/play-1-inputs.md` (inputs live on the laptop), `docs/Home.md` if it lists references
- Test: `tests/test_docs_vault.py`

- [ ] **Step 1: Write the notes,** then run `pytest tests/test_docs_vault.py -q`. Expected: all pass.
- [ ] **Step 2: Owner steps, with exact instructions given then:** the BIOS option, Fast Startup off, SSH password login off, the `main` ruleset, then the deploy key and GitHub's host key in `<root>/known_hosts`.
- [ ] **Step 3: Checks on the real machines.** Record each result in the journal note:
  - `ssh nflpc` from the laptop, with the fingerprint matching;
  - `remote install`, then a put and get of a 50 MB file with equal hashes;
  - after a restart with nobody logged in: a 60-second PyTorch CUDA job started by the worker sees the GPU. If not, stop and bring the scheduled-task fallback (spec, Power) to the owner;
  - the deploy key pushes `results/<id>` and is refused on `main`.
- [ ] **Step 4: The disconnect gate.** With a fake job, then the GPU job: close the log window, turn off the laptop's network, shut the laptop down, each just after the start and again mid-run (12 runs). Every job ends `done` and published. Fake outputs match a connected run by hash; the GPU job's are within the spread of two connected runs. Any failure: no result counts; stop and report.
- [ ] **Step 5: Power-off mid-job** (the owner cuts power during a fake job, after agreeing to it): the job reads `interrupted` and the same `run` finishes it.
- [ ] **Step 6: Commit** the notes.
