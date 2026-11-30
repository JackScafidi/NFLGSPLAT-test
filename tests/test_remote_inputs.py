"""Remote runs: what a run reads, and getting it onto the PC."""
import hashlib
import subprocess
from pathlib import Path

import pytest
import yaml

from nfl_gsplat.errors import SetupError
from nfl_gsplat.remote import inputs as inp
from nfl_gsplat.remote import snapshot as sn
from nfl_gsplat.remote.config import Play
from nfl_gsplat.settings import load
from tests.remote_fakes import LocalTransport, fake_pc

REPO = Path(__file__).resolve().parents[1]
PLAY = Play(name="p", game="g", play="play_001", sideline="s.mp4", endzone="e 1.mp4", los_yards=24)
SNAP = sn.Snapshot("a" * 40, "b" * 40, (), ())


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class Laptop:
    """A laptop's data folders, with every required input."""

    def __init__(self, root: Path):
        self.repo = root / "repo"
        self.repo.mkdir(parents=True)
        self.data, self.third = root / "data", root / "third"
        self.settings = load(environ={"NFLG_DATA_ROOT": str(self.data), "NFLG_THIRD_PARTY": str(self.third)},
                             local_yaml=root / "none.yaml")
        self.cache = root / "cache.json"
        put(self.data / "all22/g/s.mp4", b"side")
        put(self.data / "all22/g/e 1.mp4", b"end")
        put(self.data / "body_models/smplx/SMPLX_NEUTRAL.npz", b"smplx")
        put(self.data / "body_models/vposer/V02_05/snapshots/a.ckpt", b"vposer")
        put(self.data / "rosters/2024/rosters.parquet", b"roster")
        put(self.data / "rosters/2024/roster_weekly.parquet", b"weekly")
        put(self.data / "rosters/.gitkeep", b"")
        put(self.third / "SMPLest-X/pretrained_models/smplest_x_h/smplest_x_h.pth.tar", b"weights")
        put(self.third / "SMPLest-X/pretrained_models/smplest_x_h/config_base.py", b"config")
        put(self.third / "SMPLest-X/main/inference.py", b"code")
        put(self.third / "SMPLest-X/.git/HEAD", b"ref")
        put(self.repo / "yolov8m.pt", b"weights")

    def collect(self, snap=SNAP, play=PLAY):
        return inp.collect(play, snap, self.settings, self.repo, cache=self.cache)

    def send(self, t, items):
        return inp.send(t, items, lambda i: inp.local_path(i, self.settings, self.repo))


@pytest.fixture
def laptop(tmp_path):
    return Laptop(tmp_path / "laptop")


@pytest.fixture
def pc(tmp_path):
    return fake_pc(tmp_path)


@pytest.fixture
def t(pc):
    return LocalTransport(pc.root)


def test_collect_lists_everything_a_run_reads(laptop):
    got = {(i.root, i.path): (i.sha256, i.size) for i in laptop.collect()}
    assert set(got) == {
        ("data_root", "all22/g/s.mp4"), ("data_root", "all22/g/e 1.mp4"),
        ("data_root", "body_models/smplx/SMPLX_NEUTRAL.npz"),
        ("data_root", "body_models/vposer/V02_05/snapshots/a.ckpt"), ("data_root", "rosters/2024/rosters.parquet"),
        ("data_root", "rosters/2024/roster_weekly.parquet"), ("third_party", "SMPLest-X/main/inference.py"),
        ("third_party", "SMPLest-X/pretrained_models/smplest_x_h/smplest_x_h.pth.tar"),
        ("third_party", "SMPLest-X/pretrained_models/smplest_x_h/config_base.py"), ("checkout", "yolov8m.pt")}
    assert got["data_root", "all22/g/s.mp4"] == (sha(b"side"), 4)


def test_body_models_kept_elsewhere_on_the_laptop_are_found(laptop, tmp_path):
    (laptop.data / "body_models").rename(tmp_path / "bm")
    laptop.settings = load(environ={"NFLG_DATA_ROOT": str(laptop.data), "NFLG_THIRD_PARTY": str(laptop.third),
                                    "NFLG_BODY_MODELS": str(tmp_path / "bm")}, local_yaml=tmp_path / "none.yaml")
    paths = {i.path for i in laptop.collect()}
    assert "body_models/smplx/SMPLX_NEUTRAL.npz" in paths


def test_missing_required_inputs_are_all_named_before_anything_is_sent(laptop):
    (laptop.data / "all22/g/e 1.mp4").unlink()
    (laptop.data / "rosters/2024/rosters.parquet").unlink()
    (laptop.repo / "yolov8m.pt").unlink()                        # optional
    with pytest.raises(SetupError) as e:
        laptop.collect()
    assert "e 1.mp4" in str(e.value) and "rosters" in str(e.value) and "yolov8" not in str(e.value)
    assert "play-1-inputs.md" in str(e.value)


def test_only_missing_or_different_files_are_sent(laptop, pc, t):
    items = laptop.collect()
    assert laptop.send(t, items) == len(items) == 10
    assert laptop.send(t, items) == 0
    data = Path(pc.settings["data_root"])
    assert (data / "all22/g/e 1.mp4").read_bytes() == b"end"
    assert (Path(pc.settings["third_party"]) / "SMPLest-X/main/inference.py").read_bytes() == b"code"
    assert (pc.root / "checkout/yolov8m.pt").read_bytes() == b"weights"
    put(laptop.data / "all22/g/s.mp4", b"side two")
    assert laptop.send(t, laptop.collect()) == 1
    assert (data / "all22/g/s.mp4").read_bytes() == b"side two"
    assert list((pc.root / "incoming").iterdir()) == []


def test_a_damaged_file_on_the_pc_is_sent_again(laptop, pc, t):
    items = laptop.collect()
    laptop.send(t, items)
    put(Path(pc.settings["data_root"]) / "all22/g/s.mp4", b"damaged!")
    assert laptop.send(t, items) == 1


def test_a_partial_upload_never_takes_the_final_name(laptop, pc, t):
    item = next(i for i in laptop.collect() if i.path.endswith("s.mp4"))
    real_put = t.put

    def half(local, remote):
        (pc.root / remote).write_bytes(Path(local).read_bytes()[:2])

    t.put = half
    with pytest.raises(SetupError, match="s.mp4"):
        laptop.send(t, [item])
    final = Path(pc.settings["data_root"]) / "all22/g/s.mp4"
    assert not final.exists()
    t.put = real_put
    assert laptop.send(t, [item]) == 1 and final.read_bytes() == b"side"


def test_a_different_file_on_the_pc_is_kept(laptop, pc, t):
    final = put(Path(pc.settings["data_root"]) / "all22/g/s.mp4", b"older cut")
    laptop.send(t, laptop.collect())
    assert final.read_bytes() == b"side"
    assert (pc.root / "replaced" / sha(b"older cut") / "s.mp4").read_bytes() == b"older cut"


def test_attachments_are_stored_by_hash(laptop, pc, t):
    put(laptop.repo / "art/new.png", b"img")
    snap = sn.Snapshot("a" * 40, "b" * 40, (), (sn.Attachment("art/new.png", sha(b"img"), 3),))
    laptop.send(t, laptop.collect(snap))
    assert (pc.root / "files" / sha(b"img")).read_bytes() == b"img"


@pytest.mark.parametrize("path", ["../x", "/x", "C:/x", "a\\b", "a/../../x", "", "a//b", "."])
@pytest.mark.parametrize("root", ["data_root", "checkout"])
def test_an_item_cannot_leave_its_folder(t, root, path):
    for call, req in (("missing", {"items": [{"root": root, "path": path, "sha256": "0" * 64, "size": 1}]}),
                      ("accept", {"upload": "incoming/x.part",
                                  "item": {"root": root, "path": path, "sha256": "0" * 64, "size": 1}})):
        with pytest.raises(SetupError, match="not a plain path"):
            t.call(call, req)


def test_an_unknown_root_is_refused(t):
    with pytest.raises(SetupError, match="jobs"):
        t.call("missing", {"items": [{"root": "jobs", "path": "x", "sha256": "0" * 64, "size": 1}]})


@pytest.mark.parametrize("upload", ["pc.json", "incoming/../pc.json", "incoming/a/b"])
def test_accept_takes_only_uploads(t, laptop, upload):
    item = laptop.collect()[0]
    with pytest.raises(SetupError, match="upload"):
        t.call("accept", {"upload": upload, "item": vars(item)})


def test_inputs_are_not_replaced_under_a_running_job(laptop, pc, t):
    with pc.lock("gpu"):
        with pytest.raises(SetupError, match="job is running"):
            laptop.send(t, laptop.collect())
        snap = sn.Snapshot("a" * 40, "b" * 40, (), (sn.Attachment("n.png", sha(b"img"), 3),))
        put(laptop.repo / "n.png", b"img")
        only = [i for i in laptop.collect(snap) if i.root == "files"]
        assert laptop.send(t, only) == 1                         # stored by hash: nothing a job reads changes


def test_a_file_that_changes_while_it_is_sent_is_refused(laptop, pc, t):
    items = laptop.collect()
    put(laptop.data / "all22/g/s.mp4", b"edited since")
    with pytest.raises(SetupError, match="s.mp4"):
        laptop.send(t, items)


def test_hashes_are_cached_by_size_and_mtime(laptop, monkeypatch):
    first = laptop.collect()
    monkeypatch.setattr(inp, "sha256_file", lambda p: pytest.fail(f"read {p} again"))
    assert laptop.collect() == first
    monkeypatch.undo()
    put(laptop.data / "all22/g/s.mp4", b"a longer clip")
    assert laptop.collect() != first


def test_a_broken_cache_file_is_rebuilt(laptop):
    laptop.cache.write_text("{not json")
    assert len(laptop.collect()) == 10


def test_the_input_list_is_well_formed():
    rows = yaml.safe_load((REPO / "configs" / "remote_inputs.yaml").read_text(encoding="utf-8"))
    assert all(set(r) == {"root", "glob", "required"} for r in rows)
    assert {r["root"] for r in rows} <= {"data_root", "third_party", "checkout"}


# --- the snapshot ---

@pytest.fixture
def code(tmp_path):
    r = tmp_path / "code"
    r.mkdir()
    for a in (["init", "-q"], ["config", "user.name", "t"], ["config", "user.email", "t@example.invalid"]):
        subprocess.run(["git", *a], cwd=r, check=True)
    put(r / "a.py", b"a = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=r, check=True)
    subprocess.run(["git", "commit", "-qm", "c"], cwd=r, check=True)
    put(r / "a.py", b"a = 2\n")
    return r


def test_a_snapshot_reaches_the_pc_once(code, pc, t):
    snap = sn.make(code)
    assert inp.send_bundle(t, code, snap) is True
    assert inp.send_bundle(t, code, snap) is False
    out = subprocess.run(["git", "show", f"{snap.sha}:a.py"], cwd=pc.root / "code.git", capture_output=True, check=True)
    assert out.stdout == b"a = 2\n"


def test_a_bundle_with_the_wrong_hash_is_refused(code, pc, t):
    snap = sn.make(code)
    real_put = t.put
    t.put = lambda local, remote: (pc.root / remote).write_bytes(Path(local).read_bytes()[:-3])
    with pytest.raises(SetupError, match="snapshot"):
        inp.send_bundle(t, code, snap)
    t.put = real_put
    assert inp.send_bundle(t, code, snap) is True


def test_a_bundle_holding_another_snapshot_is_refused(code, pc, t, tmp_path):
    snap = sn.make(code)
    out = tmp_path / "b.bundle"
    sn.bundle(code, snap, out)
    t.put(out, "incoming/u.part")
    with pytest.raises(SetupError, match="snapshot"):
        t.call("accept_bundle", {"upload": "incoming/u.part", "sha": "c" * 40, "sha256": sha(out.read_bytes())})


@pytest.mark.parametrize("bad", ["--upload-pack=x", "HEAD", "refs/heads/main", "A" * 40])
def test_a_snapshot_name_must_be_a_full_hash(t, bad):
    with pytest.raises(SetupError, match="snapshot"):
        t.call("missing", {"items": [], "snapshot": bad})


@pytest.mark.parametrize("file", ["data/body_models/smplx/SMPLX_NEUTRAL.npz", "data/rosters/2024/rosters.parquet",
                                  "data/rosters/2024/roster_weekly.parquet",
                                  "third/SMPLest-X/main/inference.py",
                                  "third/SMPLest-X/pretrained_models/smplest_x_h/smplest_x_h.pth.tar",
                                  "third/SMPLest-X/pretrained_models/smplest_x_h/config_base.py"])
def test_each_file_the_pipeline_loads_is_required_by_name(laptop, file):
    (laptop.data.parent / file).unlink()
    put(laptop.data / "body_models/smplx/SMPLX_MALE.npz")           # near misses do not count
    put(laptop.third / "SMPLest-X/README.md")
    with pytest.raises(SetupError, match=Path(file).name.replace(".", r"\.")):
        laptop.collect()


def test_a_file_listed_twice_is_sent_once(laptop):
    items = laptop.collect()
    assert len({(i.root, i.path) for i in items}) == len(items)
