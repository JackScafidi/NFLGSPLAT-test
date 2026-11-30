"""Remote runs: what is published, where, and nothing else."""
import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote.pc import publish as pub
from nfl_gsplat.remote.pc import results as rs
from nfl_gsplat.remote.pc.store import AgentError
from tests.remote_fakes import REPORT, FakeRun, LocalTransport, fake_pc, wait_for

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not on PATH")


def git(where, *args, check=True, text=True):
    r = subprocess.run(["git", *args], cwd=where, capture_output=True, text=text)
    assert not check or r.returncode == 0, r.stderr
    return r.stdout.strip() if text else r.stdout


@pytest.fixture
def bare(tmp_path):
    b = tmp_path / "results.git"
    b.mkdir()
    git(b, "init", "-q", "--bare", "-b", "main")
    return b


@pytest.fixture
def pc(tmp_path, bare):
    return fake_pc(tmp_path, results_url=str(bare))


@pytest.fixture
def t(pc):
    return LocalTransport(pc.root)


@pytest.fixture
def run(tmp_path, pc, t):
    r = FakeRun(tmp_path, pc, t)
    yield r
    r.cleanup()


def refs(bare):
    return git(bare, "for-each-ref", "--format=%(refname)").splitlines()


def branch(job):
    return f"refs/heads/results/{job['id']}"


JOB = {"id": "20261130-010203-abcdef0", "state": "done", "stage": "hifi", "stages": ["hifi"],
       "play": {"name": "fake-play"}, "base": "b" * 40, "changed": [], "started": "2026-11-30T01:02:03Z",
       "ended": None, "resumes": None, "failed_after": None, "checks": "passed", "error": None, "hashes": {},
       "video": "made", "published": False, "publish_error": None}


@pytest.fixture
def ready(pc):
    """A finished job's files, without running one."""
    d = pc.root / "jobs" / JOB["id"]
    d.mkdir(parents=True)
    (d / "public_720.mp4").write_bytes(b"\0\0\0\x18ftypisom" + b"video")
    (d / "measures.json").write_text(json.dumps(rs.public_measures(REPORT)))
    job = json.loads(json.dumps(JOB))
    pc.write_job(job)
    return job


def test_a_finished_run_publishes_exactly_three_files(run, pc, bare):
    job = run.finish(run.start())
    assert job["published"] is True and job["publish_error"] is None, job["publish_error"]
    assert refs(bare) == [branch(job)]
    ref = branch(job)
    assert git(bare, "ls-tree", "-r", "--name-only", ref).splitlines() == sorted(pub.ALLOWED)
    root = git(bare, "rev-list", "--max-parents=0", ref)
    assert "\n" not in root                                     # one root: no code history
    j = pc.root / "jobs" / job["id"]
    assert git(bare, "show", f"{ref}:render.mp4", text=False) == (j / "public_720.mp4").read_bytes()
    assert json.loads(git(bare, "show", f"{ref}:measures.json")) == rs.public_measures(REPORT)
    page = rs.parse_status(git(bare, "show", f"{ref}:README.md"))
    assert page["state"] == "done" and page["video"] == "published" and page["checks"] == "passed"
    assert page["render.mp4 sha256"] == hashlib.sha256((j / "public_720.mp4").read_bytes()).hexdigest()


def test_nothing_private_is_in_any_published_object(run, bare, tmp_path):
    run.edit("label.txt", "secret edit\n")
    run.finish(run.start())
    names = git(bare, "log", "--all", "--format=", "--name-only").split()
    assert set(names) == set(pub.ALLOWED)
    everything = git(bare, "cat-file", "--batch-all-objects", "--batch", text=False)
    for private in (b"secret edit", b"footage render", str(tmp_path).encode(), b"label.txt", b"s.mp4"):
        assert private not in everything


def test_status_updates_move_the_branch_forward(run, pc, bare):
    run.hold("two")
    job = pc.read_job(run.start())
    wait_for(lambda: branch(job) in refs(bare))
    wait_for(lambda: rs.parse_status(git(bare, "show", f"{branch(job)}:README.md")).get("stage") == "one")
    assert rs.parse_status(git(bare, "show", f"{branch(job)}:README.md"))["state"] == "running"
    assert git(bare, "ls-tree", "--name-only", branch(job)) == "README.md"
    early = git(bare, "rev-parse", branch(job))
    run.release("two")
    job = run.finish(job["id"])
    git(bare, "merge-base", "--is-ancestor", early, branch(job))
    assert int(git(bare, "rev-list", "--count", branch(job))) >= 4


def test_the_author_is_generic(run, bare):
    job = run.finish(run.start())
    who = set(git(bare, "log", "--format=%an <%ae>|%cn <%ce>", branch(job)).splitlines())
    assert who == {"nflg-agent <agent@nflg.invalid>|nflg-agent <agent@nflg.invalid>"}


def test_a_failed_run_publishes_only_its_status(run, bare):
    run.fail("two")
    job = run.finish(run.start())
    assert git(bare, "ls-tree", "--name-only", branch(job)) == "README.md"
    page = rs.parse_status(git(bare, "show", f"{branch(job)}:README.md"))
    assert page["state"] == "failed" and page["failed after"] == "one"


def test_a_held_video_is_not_published(run, bare):
    run.edit("say_footage.txt", "x")
    job = run.finish(run.start())
    assert git(bare, "ls-tree", "--name-only", branch(job)).splitlines() == ["README.md", "measures.json"]
    assert rs.parse_status(git(bare, "show", f"{branch(job)}:README.md"))["video"] == "held"


@pytest.mark.parametrize("name", ["log.txt", "field_texture.npz", "frames/0001.png", "../README.md", "Render.mp4", ""])
def test_any_other_name_is_refused(pc, bare, ready, name):
    with pytest.raises(rs.Unsafe):
        pub.push(pc, ready, {"README.md": b"# x\n", name: b"x"})
    assert refs(bare) == []


@pytest.mark.parametrize("job_id", ["main", "x", "../main", "20261130-010203-abcdef0/x", "20261130-010203-ABCDEF0",
                                    "20261130-010203-abcdef0\n"])
def test_any_other_ref_is_refused(pc, bare, ready, job_id):
    with pytest.raises(AgentError):
        pub.push(pc, {**ready, "id": job_id}, {"README.md": b"# x\n"})
    assert refs(bare) == []


def test_an_mp4_from_anywhere_but_this_jobs_public_render_is_refused(pc, bare, ready, tmp_path):
    other = tmp_path / "play.mp4"
    other.write_bytes(b"\0\0\0\x18ftypisom" + b"footage render")
    for bad in (other, other.read_bytes()):
        with pytest.raises(rs.Unsafe, match="render.mp4"):
            pub.push(pc, ready, {"README.md": b"# x\n", "render.mp4": bad})
    mine = pc.root / "jobs" / ready["id"] / "public_720.mp4"
    mine.write_bytes(b"PK\x03\x04 a renamed npz")
    with pytest.raises(rs.Unsafe, match="render.mp4"):
        pub.push(pc, ready, {"README.md": b"# x\n", "render.mp4": mine})
    assert refs(bare) == []


def test_a_video_whose_checks_did_not_pass_is_refused(pc, bare, ready):
    mine = pc.root / "jobs" / ready["id"] / "public_720.mp4"
    with pytest.raises(rs.Unsafe, match="checks"):
        pub.push(pc, {**ready, "checks": "failed: x"}, {"README.md": b"# x\n", "render.mp4": mine})


@pytest.mark.parametrize("data", [b'{"ids_drawn": 1, "extra": 2}', b'{"steps": {"worst": [1]}}', b"not json",
                                  b'{"ids_drawn": "C:/x"}'])
def test_measures_with_anything_else_in_them_are_refused(pc, bare, ready, data):
    with pytest.raises(rs.Unsafe, match="measures.json"):
        pub.push(pc, ready, {"README.md": b"# x\n", "measures.json": data})


def test_unsafe_text_stops_the_push_and_says_why(pc, bare, ready, t):
    ready["play"]["name"] = "someone@example.com"
    pc.write_job(ready)
    with pytest.raises(SetupError, match="email"):
        t.call("publish", {"job": ready["id"]})
    assert refs(bare) == []
    job = pc.read_job(ready["id"])
    assert job["published"] is False and "email" in job["publish_error"]


def test_a_video_over_the_limit_stays_and_the_page_says_so(pc, bare, ready, monkeypatch):
    monkeypatch.setattr(pub, "MAX", 5)
    pub.publish(pc, ready)
    assert git(bare, "ls-tree", "--name-only", branch(ready)).splitlines() == ["README.md", "measures.json"]
    assert rs.parse_status(git(bare, "show", f"{branch(ready)}:README.md"))["video"] == "too large, kept on the PC"


def test_a_failed_push_leaves_the_job_done_not_published_and_retry_works(run, pc, bare, t, tmp_path):
    bare.rename(tmp_path / "gone.git")
    job = run.finish(run.start())
    assert job["state"] == "done" and job["published"] is False and job["publish_error"]
    (tmp_path / "gone.git").rename(bare)
    t.call("publish", {"job": job["id"]})
    job = pc.read_job(job["id"])
    assert job["published"] is True and job["publish_error"] is None
    assert sorted(git(bare, "ls-tree", "--name-only", branch(job)).splitlines()) == sorted(pub.ALLOWED)


def test_publishing_twice_is_harmless(run, pc, bare, t):
    job = run.finish(run.start())
    before = git(bare, "rev-parse", f"{branch(job)}^{{tree}}")
    t.call("publish", {"job": job["id"]})
    assert git(bare, "rev-parse", f"{branch(job)}^{{tree}}") == before


def test_a_branch_someone_else_moved_is_not_overwritten(run, pc, bare, t, tmp_path):
    job = run.finish(run.start())
    w = tmp_path / "w"
    git(tmp_path, "clone", "-q", "-b", f"results/{job['id']}", str(bare), str(w))
    (w / "README.md").write_text("theirs")
    git(w, "-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-qam", "theirs")
    git(w, "push", "-q")
    with pytest.raises(SetupError, match="changed"):
        t.call("publish", {"job": job["id"]})
    assert git(bare, "show", f"{branch(job)}:README.md") == "theirs"


def test_a_running_job_is_published_by_its_worker_only(run, t):
    run.hold("one")
    job = run.start()
    with pytest.raises(SetupError, match="running"):
        t.call("publish", {"job": job})


def test_no_results_url_means_done_not_published(tmp_path):
    pc = fake_pc(tmp_path)
    r = FakeRun(tmp_path, pc, LocalTransport(pc.root))
    job = r.finish(r.start())
    assert job["state"] == "done" and job["published"] is False and "results_url" in job["publish_error"]
    r.cleanup()


def test_an_interrupted_jobs_page_is_put_right_when_it_is_resumed(run, pc, bare):
    from tests.test_remote_jobs import kill_worker
    run.hold("two")
    first = pc.read_job(run.start())
    wait_for(lambda: pc.read_job(first["id"])["stages"] == ["one"])
    wait_for(lambda: branch(first) in refs(bare))
    kill_worker(pc.read_job(first["id"]))
    wait_for(lambda: not pc.is_locked("gpu"))
    run.release("two")
    run.finish(run.start())
    assert rs.parse_status(git(bare, "show", f"{branch(first)}:README.md"))["state"] == "interrupted"


@pytest.mark.parametrize("ok", [True, False])
def test_shutdown_after_waits_for_a_successful_publish(tmp_path, bare, ok):
    flag = tmp_path / "shut.txt"
    cmd = [sys.executable, "-c", f"open({str(flag)!r}, 'w').close()"]
    pc = fake_pc(tmp_path, results_url=str(bare if ok else tmp_path / "nowhere.git"), shutdown_cmd=cmd)
    r = FakeRun(tmp_path, pc, LocalTransport(pc.root))
    job = r.finish(r.start(shutdown_after=True))
    assert job["state"] == "done" and job["published"] is ok
    assert flag.exists() is ok
    r.cleanup()


def test_shutdown_after_does_not_follow_a_failure(tmp_path, bare):
    flag = tmp_path / "shut.txt"
    pc = fake_pc(tmp_path, results_url=str(bare), shutdown_cmd=[sys.executable, "-c", f"open({str(flag)!r}, 'w')"])
    r = FakeRun(tmp_path, pc, LocalTransport(pc.root))
    r.fail("two")
    assert r.finish(r.start(shutdown_after=True))["state"] == "failed"
    assert not flag.exists()
    r.cleanup()


# --- reaching GitHub ---

@pytest.mark.parametrize("url", ["https://github.com/x/y.git", "http://x/y", "git://x/y", "ext::sh -c x"])
def test_only_ssh_addresses_are_published_to(tmp_path, url):
    """Over https, Git would use the owner's own sign-in, which can change the code."""
    pc = fake_pc(tmp_path, results_url=url)
    with pytest.raises(AgentError, match="SSH"):
        pub.remote(pc)


def test_an_ssh_address_needs_the_deploy_key(tmp_path):
    pc = fake_pc(tmp_path, results_url="git@github.com:x/y.git")
    with pytest.raises(AgentError, match="deploy_key"):
        pub.remote(pc)
    pc = fake_pc(tmp_path / "b", results_url="git@github.com:x/y.git", deploy_key=str(tmp_path / "absent"))
    with pytest.raises(AgentError, match="deploy_key"):
        pub.remote(pc)


def test_only_the_deploy_key_and_known_hosts_are_used(tmp_path):
    key = tmp_path / "my keys" / "k"
    key.parent.mkdir()
    key.write_text("x")
    pc = fake_pc(tmp_path, results_url="git@github.com:x/y.git", deploy_key=str(key))
    url, env = pub.remote(pc)
    ssh = env["GIT_SSH_COMMAND"]
    assert url == "git@github.com:x/y.git"
    assert f'"{key.as_posix()}"' in ssh and "IdentitiesOnly=yes" in ssh and "IdentityAgent=none" in ssh
    assert "BatchMode=yes" in ssh and "StrictHostKeyChecking=yes" in ssh
    assert f'UserKnownHostsFile="{(pc.root / "known_hosts").as_posix()}"' in ssh
    assert "-F" in ssh                                          # not the owner's ssh config
