"""Remote runs: the code snapshot a run is made from."""
import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import snapshot as sn


def git(repo, *args, check=True):
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if check and r.returncode:
        raise AssertionError(r.stderr)
    return r.stdout.strip()


def write(repo, rel, data="x\n"):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return p


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.name", "t")
    git(r, "config", "user.email", "t@example.invalid")
    git(r, "config", "core.autocrlf", "false")
    write(r, ".gitignore", "data/\nlocal.yaml\n")
    write(r, "code.py", "a = 1\n")
    write(r, "gone.py", "b = 1\n")
    write(r, "logo.png", b"old image")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "first")
    return r


def show(repo, snap, path):
    return subprocess.run(["git", "show", f"{snap.sha}:{path}"], cwd=repo, capture_output=True, check=True).stdout


def tree(repo, snap):
    return set(git(repo, "ls-tree", "-r", "--name-only", snap.sha).splitlines())


def test_snapshot_holds_uncommitted_new_and_deleted_files(repo):
    write(repo, "code.py", "a = 2\n")
    write(repo, "new dir/new file.py", "c = 1\n")
    (repo / "gone.py").unlink()
    s = sn.make(repo)
    assert show(repo, s, "code.py") == b"a = 2\n"
    assert show(repo, s, "new dir/new file.py") == b"c = 1\n"
    assert "gone.py" not in tree(repo, s)
    assert s.base == git(repo, "rev-parse", "HEAD")
    assert s.changed == ("code.py", "gone.py", "new dir/new file.py")


def test_staged_edits_are_in_the_snapshot_as_they_are_on_disk(repo):
    write(repo, "code.py", "a = 2\n")
    git(repo, "add", "code.py")
    write(repo, "code.py", "a = 3\n")
    assert show(repo, sn.make(repo), "code.py") == b"a = 3\n"


def test_a_staged_deletion_is_in_the_snapshot(repo):
    git(repo, "rm", "-q", "gone.py")
    assert "gone.py" not in tree(repo, sn.make(repo))


def test_owner_index_branch_and_files_are_untouched(repo):
    write(repo, "code.py", "a = 2\n")
    git(repo, "add", "code.py")
    write(repo, "new.py")
    (repo / "gone.py").unlink()

    def state():
        files = {p.relative_to(repo).as_posix(): p.read_bytes() for p in repo.rglob("*")
                 if p.is_file() and ".git" not in p.parts}
        return (git(repo, "rev-parse", "HEAD"), git(repo, "branch", "--show-current"),
                hashlib.sha256((repo / ".git" / "index").read_bytes()).hexdigest(),
                git(repo, "branch", "-a"), git(repo, "stash", "list"), files)

    before = state()
    sn.make(repo)
    assert state() == before


def test_an_unchanged_tree_gives_the_same_snapshot(repo):
    write(repo, "code.py", "a = 2\n")
    first = sn.make(repo)
    assert sn.make(repo) == first
    write(repo, "code.py", "a = 3\n")
    assert sn.make(repo).sha != first.sha


def test_a_clean_tree_is_the_head_commits_tree(repo):
    s = sn.make(repo)
    assert git(repo, "rev-parse", f"{s.sha}^{{tree}}") == git(repo, "rev-parse", "HEAD^{tree}")
    assert s.changed == () and s.attachments == ()


def test_the_author_is_generic(repo):
    s = sn.make(repo)
    assert git(repo, "log", "-1", "--format=%an <%ae> %cn <%ce>", s.sha) == (
        "nflg-snapshot <snapshot@nflg.invalid> nflg-snapshot <snapshot@nflg.invalid>")


def test_ignored_files_stay_out(repo):
    write(repo, "data/clip.mp4", b"video")
    write(repo, "local.yaml")
    s = sn.make(repo)
    assert s.attachments == () and s.changed == ()


@pytest.mark.parametrize("name", [".env", ".env.local", "sub/kaggle.json", "key.pem", "id_ed25519", "sub/id_rsa.pub",
                                  "Remote.YAML"])
def test_files_that_look_like_secrets_stop_the_run(repo, name):
    write(repo, name)
    with pytest.raises(SetupError, match=name.split("/")[-1].replace(".", r"\.")):
        sn.make(repo)


def test_code_that_starts_with_id_is_not_a_secret(repo):
    write(repo, "id_pairing.py")
    assert sn.make(repo).changed == ("id_pairing.py",)


def test_a_force_staged_secret_stops_the_run_too(repo):
    write(repo, "local.yaml")
    git(repo, "add", "-f", "local.yaml")
    with pytest.raises(SetupError, match="local.yaml"):
        sn.make(repo)


def test_media_and_large_files_travel_beside_the_snapshot(repo):
    clip = write(repo, "clips/new.MP4", b"video bytes")
    big = write(repo, "big.bin", b"0" * (sn.MAX_BYTES + 1))
    edge = write(repo, "edge.bin", b"0" * sn.MAX_BYTES)
    s = sn.make(repo)
    assert [(a.path, a.sha256, a.size) for a in s.attachments] == [
        (p, hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_size)
        for p, f in (("big.bin", big), ("clips/new.MP4", clip))]
    assert tree(repo, s) & {"big.bin", "clips/new.MP4"} == set()
    assert "edge.bin" in tree(repo, s) and edge.exists()


def test_attached_media_never_enters_the_owners_object_store(repo):
    write(repo, "new.mp4", b"footage")
    blob = git(repo, "hash-object", "new.mp4")
    sn.make(repo)
    assert git(repo, "cat-file", "-t", blob, check=False) == ""


def test_a_changed_tracked_image_keeps_its_old_version_in_the_tree(repo):
    write(repo, "logo.png", b"new image")
    s = sn.make(repo)
    assert show(repo, s, "logo.png") == b"old image"
    assert [a.path for a in s.attachments] == ["logo.png"]
    assert s.attachments[0].sha256 == hashlib.sha256(b"new image").hexdigest()


def test_a_staged_image_is_attached_and_not_in_the_tree(repo):
    write(repo, "new.png", b"img")
    git(repo, "add", "new.png")
    s = sn.make(repo)
    assert "new.png" not in tree(repo, s) and [a.path for a in s.attachments] == ["new.png"]


def test_a_nested_repository_stops_the_run(repo):
    write(repo, "nested/f.py")
    git(repo / "nested", "init", "-q")
    with pytest.raises(SetupError, match="nested"):
        sn.make(repo)


def test_a_merge_conflict_stops_the_run(repo):
    git(repo, "switch", "-q", "-c", "other")
    write(repo, "code.py", "a = 5\n")
    git(repo, "commit", "-qam", "o")
    git(repo, "switch", "-q", "main")
    write(repo, "code.py", "a = 6\n")
    git(repo, "commit", "-qam", "m")
    git(repo, "merge", "other", check=False)
    with pytest.raises(SetupError, match="conflict"):
        sn.make(repo)


def test_bundle_gives_the_snapshot_to_an_empty_bare_repo(repo, tmp_path):
    write(repo, "code.py", "a = 2\n")
    s = sn.make(repo)
    out, bare = tmp_path / "s.bundle", tmp_path / "bare.git"
    sn.bundle(repo, s, out)
    git(tmp_path, "init", "-q", "--bare", str(bare))
    git(bare, "fetch", "-q", str(out), f"refs/snapshots/{s.sha}:refs/snapshots/{s.sha}")
    assert git(bare, "cat-file", "-t", s.sha) == "commit"
    assert git(bare, "show", f"{s.sha}:code.py") == "a = 2"


def test_patch_is_the_uncommitted_edit(repo):
    write(repo, "code.py", "a = 2\n")
    text = sn.patch(repo, sn.make(repo))
    assert "-a = 1" in text and "+a = 2" in text


def test_it_works_from_a_worktree_and_ignores_git_environment(repo, tmp_path, monkeypatch):
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", str(wt))
    write(wt, "code.py", "a = 9\n")
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nowhere"))
    s = sn.make(wt)
    for k in ("GIT_INDEX_FILE", "GIT_DIR"):
        monkeypatch.delenv(k)
    assert show(Path(wt), s, "code.py") == b"a = 9\n"
    assert "GIT_DIR" not in os.environ


def test_a_same_size_edit_in_the_same_instant_is_not_missed(repo):
    """Git tells such an edit by the index file's own time, so the copy must keep it."""
    for i in range(15):
        write(repo, "code.py", f"a = {i:03d}\n")
        git(repo, "add", "code.py")
        write(repo, "code.py", f"b = {i:03d}\n")
        assert show(repo, sn.make(repo), "code.py") == f"b = {i:03d}\n".encode()
