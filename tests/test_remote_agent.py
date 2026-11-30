"""Remote runs: the agent on the PC, its folders and locks, and the transport."""
import ast
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from tests.remote_fakes import LocalTransport, fake_pc

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import transport as tr
from nfl_gsplat.remote.config import RemoteConfig
from nfl_gsplat.remote.pc import store as st

REPO = Path(__file__).resolve().parents[1]
PC = REPO / "nfl_gsplat" / "remote" / "pc"


@pytest.fixture
def pc(tmp_path):
    return fake_pc(tmp_path)


@pytest.fixture
def t(pc):
    return LocalTransport(pc.root)


def test_pc_code_imports_only_the_standard_library():
    bad = []
    for f in PC.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            bad += [f"{f.name}: {n}" for n in names if n.split(".")[0] not in sys.stdlib_module_names]
    assert bad == []


def test_agent_version_depends_on_content_not_time(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    for f in PC.glob("*.py"):
        (src / f.name).write_bytes(f.read_bytes())
    v1 = tr.build_agent(tmp_path / "a.pyz", src)
    for f in src.glob("*.py"):
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))    # touched, other line endings
    assert tr.build_agent(tmp_path / "b.pyz", src) == v1 == tr.agent_version()
    assert (tmp_path / "a.pyz").read_bytes() == (tmp_path / "b.pyz").read_bytes()
    (src / "store.py").write_bytes((src / "store.py").read_bytes() + b"# x\n")
    assert tr.build_agent(tmp_path / "c.pyz", src) != v1


def test_hello_reports_version_root_and_free_space(pc, t):
    r = t.call("hello")
    assert r["version"] == tr.agent_version()
    assert Path(r["root"]) == pc.root
    assert r["free_gb"] > 0 and r["settings_error"] is None


def test_hello_works_before_pc_json_is_filled_in(pc, t):
    (pc.root / "pc.json").unlink()
    assert "pc.json" in t.call("hello")["settings_error"]


def test_an_unknown_command_fails_with_json_not_a_traceback(pc, t):
    r = subprocess.run([sys.executable, str(t.agent), "explode"], input="{}", capture_output=True, text=True)
    assert r.returncode == 1 and r.stderr == ""
    reply = json.loads(r.stdout.splitlines()[-1])
    assert reply["ok"] is False and "explode" in reply["error"]


@pytest.mark.parametrize("stdin", ["not json", "[1]"])
def test_a_bad_request_fails_with_json(t, stdin):
    r = subprocess.run([sys.executable, str(t.agent), "hello"], input=stdin, capture_output=True, text=True)
    assert r.returncode == 1 and json.loads(r.stdout.splitlines()[-1])["ok"] is False


@pytest.mark.parametrize("change, named", [
    ({"data_root": None}, "data_root"), ({"bash": 3}, "bash"), ({"extra": 1}, "extra"),
    ({"min_free_gb": "x"}, "min_free_gb"), ({"shutdown_cmd": "shutdown"}, "shutdown_cmd"),
    ({"data_root": "relative/data"}, "data_root")])
def test_a_bad_pc_json_names_the_key(pc, change, named):
    data = json.loads((pc.root / "pc.json").read_text())
    (pc.root / "pc.json").write_text(json.dumps({**data, **change}))
    with pytest.raises(st.AgentError, match=named):
        st.Store(pc.root).settings  # noqa: B018


def test_pc_json_defaults(pc):
    data = json.loads((pc.root / "pc.json").read_text())
    for k in ("min_free_gb", "shutdown_cmd", "deploy_key", "results_url"):
        data.pop(k, None)
    (pc.root / "pc.json").write_text(json.dumps(data))
    s = st.Store(pc.root).settings
    assert s["min_free_gb"] == 20 and s["shutdown_cmd"] == ["shutdown", "/s", "/t", "5"]
    assert s["deploy_key"] is None and s["results_url"] is None


def test_a_lock_is_released_when_its_process_is_killed(pc):
    code = ("import sys,time; sys.path.insert(0, sys.argv[1]);"
            "from nfl_gsplat.remote.pc.store import Store;"
            "c = Store(__import__('pathlib').Path(sys.argv[2])).lock('gpu'); c.__enter__(); print('held', flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", code, str(REPO), str(pc.root)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "held"
    assert pc.is_locked("gpu")
    with pytest.raises(st.Busy):
        with pc.lock("gpu", wait=0.1):
            pass
    p.kill()
    p.wait()
    end = time.monotonic() + 5
    while pc.is_locked("gpu") and time.monotonic() < end:
        time.sleep(0.05)
    assert not pc.is_locked("gpu")


def test_a_lock_is_released_after_the_block(pc):
    with pc.lock("gpu"):
        assert pc.is_locked("gpu")
    assert not pc.is_locked("gpu")


def test_looking_at_a_lock_does_not_make_a_taker_fail(pc):
    import threading
    stop = threading.Event()

    def look():
        while not stop.is_set():
            pc.is_locked("gpu")

    w = threading.Thread(target=look)
    w.start()
    try:
        for _ in range(50):
            with pc.lock("gpu"):
                pass
    finally:
        stop.set()
        w.join()


JOB = "20261130-010203-abcdef0"


def test_jobs_are_written_and_read(pc):
    pc.write_job({"id": JOB, "state": "done"})
    assert pc.read_job(JOB)["state"] == "done"
    assert [j["id"] for j in pc.jobs()] == [JOB]


def test_job_files_are_replaced_whole(pc, monkeypatch):
    pc.write_job({"id": JOB, "state": "running"})
    with pytest.raises(TypeError):
        pc.write_job({"id": JOB, "state": {1, 2}})               # not JSON: fails while writing
    assert pc.read_job(JOB)["state"] == "running"
    assert [p.name for p in (pc.root / "jobs" / JOB).iterdir()] == ["job.json"]


@pytest.mark.parametrize("job", ["../x", "x", "20261130-010203-abcdef0/../..", ""])
def test_a_job_id_cannot_leave_the_jobs_folder(pc, job):
    with pytest.raises(st.AgentError, match="job"):
        pc.read_job(job)


def test_an_unknown_job_is_named(pc):
    with pytest.raises(st.AgentError, match=JOB):
        pc.read_job(JOB)


@pytest.mark.parametrize("remote", ["../x", "/etc/x", "C:/x", "a/../../x", "a\\..\\x", "", "a b", "incoming/x;y"])
def test_paths_outside_the_root_are_refused(t, tmp_path, remote):
    f = tmp_path / "f"
    f.write_text("x")
    with pytest.raises(SetupError):
        t.put(f, remote)
    with pytest.raises(SetupError):
        t.get(remote, tmp_path / "g")


def test_put_and_get_round_trip(pc, t, tmp_path):
    f = tmp_path / "f.bin"
    f.write_bytes(bytes(range(256)))
    t.put(f, "incoming/f.part")
    assert (pc.root / "incoming" / "f.part").read_bytes() == f.read_bytes()
    t.get("incoming/f.part", tmp_path / "back.bin")
    assert (tmp_path / "back.bin").read_bytes() == f.read_bytes()


def test_a_failed_call_raises_with_the_agents_words(t):
    with pytest.raises(SetupError, match="explode"):
        t.call("explode")


def test_an_agent_that_differs_from_the_laptops_is_refused(pc, t, monkeypatch):
    assert tr.require_agent(t)["version"] == tr.agent_version()
    monkeypatch.setattr(tr, "agent_version", lambda: "other")
    with pytest.raises(SetupError, match="remote install"):
        tr.require_agent(t)


# --- the real transport, with the commands it would run captured ---

CFG = RemoteConfig("nflpc", "C:/nflg", "C:/Python311/python.exe", Path("r"), "u")


def _captured(monkeypatch, returncode=0, stdout=b'{"ok": true}\n', stderr=b""):
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        return subprocess.CompletedProcess(argv, returncode, stdout, stderr)

    monkeypatch.setattr(tr.subprocess, "run", run)
    return calls


def test_ssh_call_never_prompts_and_uses_windows_paths(monkeypatch):
    calls = _captured(monkeypatch)
    assert tr.SshTransport(CFG).call("hello", {"a": 1}) == {"ok": True}
    argv, kw = calls[0]
    assert argv[0] == "ssh" and "BatchMode=yes" in argv and "ConnectTimeout=10" in argv
    assert argv[-2:] == ["nflpc", r"C:\Python311\python.exe C:\nflg\agent.pyz hello"]
    assert json.loads(kw["input"]) == {"a": 1}


def test_scp_puts_and_gets_under_the_root(monkeypatch, tmp_path):
    calls = _captured(monkeypatch)
    f = tmp_path / "clip one.mp4"
    f.write_bytes(b"x")
    tr.SshTransport(CFG).put(f, "incoming/u.part")
    argv, kw = calls[0]
    assert argv[0] == "scp" and "-B" in argv and argv[-1] == "nflpc:C:/nflg/incoming/u.part"
    assert argv[-2] == "./clip one.mp4" and Path(kw["cwd"]) == tmp_path


@pytest.mark.parametrize("stderr", [b"Host key verification failed.", b"jacks@pc: Permission denied (publickey)."])
def test_a_refused_login_says_to_connect_by_hand_once(monkeypatch, stderr):
    _captured(monkeypatch, 255, b"", stderr)
    with pytest.raises(SetupError, match="ssh nflpc"):
        tr.SshTransport(CFG).call("hello")


def test_an_unreachable_pc_raises_unreachable(monkeypatch):
    _captured(monkeypatch, 255, b"", b"ssh: connect to host nflpc port 22: Connection timed out")
    with pytest.raises(tr.Unreachable):
        tr.SshTransport(CFG).call("hello")


def test_a_pc_without_the_agent_says_to_install(monkeypatch):
    _captured(monkeypatch, 2, b"", b"can't open file 'C:\\nflg\\agent.pyz'")
    with pytest.raises(SetupError, match="remote install"):
        tr.SshTransport(CFG).call("hello")
