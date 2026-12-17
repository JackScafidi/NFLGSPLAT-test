"""The docs/ vault keeps its own rules (docs/CLAUDE.md).

Indexes and links are kept by hand, so drift is easy and silent: a note left
out of its index, a link to a renamed file, a decision whose status differs
between its note and the index. These checks make that drift fail the build.

Legacy notes (the archive and the root-level HANDOFF-era files) predate the
rules: they are only link-checked.
"""
import json
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"

# folder -> its index note (every other note in the folder must be linked from it)
INDEXES = {
    "Decisions": "Decisions.md",
    "Journal": "Journal.md",
    "Findings": "Findings.md",
    "Plays": "Plays.md",
    "Concepts": "Concepts.md",
    "Archive": "Archive.md",
    "Superpowers/specs": "../Specs-and-plans.md",
    "Superpowers/plans": "../Specs-and-plans.md",
}

# folder -> (front matter type, keys every note there must carry)
FRONT_MATTER = {
    "Decisions": ("decision", ("date", "status")),
    "Journal": ("journal", ("date",)),
    "Plays": ("play", ("date", "status")),
    "Concepts": ("concept", ("updated", "status")),
    "Findings": ("findings", ()),
    "Reference": ("reference", ()),
}

# folders under the current rules, where [[wikilinks]] are not allowed
NO_WIKILINKS = ("Decisions", "Journal", "Plays", "Concepts", "Findings", "Reference")

_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_FENCE = re.compile(r"^```.*?^```", re.S | re.M)
_CODE = re.compile(r"`[^`\n]*`")


def _prose(text: str) -> str:
    """The text with fenced blocks and inline code removed (examples, not links)."""
    return _CODE.sub("", _FENCE.sub("", text))


def _notes(folder: str = "") -> list[Path]:
    root = DOCS / folder
    return sorted(p for p in root.glob("*.md") if p.name != "README.md")


def _all_notes() -> list[Path]:
    return sorted(p for p in DOCS.rglob("*.md") if ".obsidian" not in p.parts)


def _front_matter(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    return yaml.safe_load(text[4:end]) or {}


def _local_links(path: Path) -> list[str]:
    out = []
    for target in _LINK.findall(_prose(path.read_text(encoding="utf-8"))):
        target = target.split("#")[0]
        if target and not re.match(r"[a-z][a-z0-9+.-]*:", target):     # skip https:, mailto: ...
            out.append(target)
    return out


_LINKED_FILES = [*_all_notes(), REPO / "CLAUDE.md", REPO / "README.md",
                 *sorted((REPO / "archive").rglob("README.md"))]     # the repo-root code archive


@pytest.mark.parametrize("path", _LINKED_FILES, ids=lambda p: p.relative_to(REPO).as_posix())
def test_every_relative_link_resolves(path):
    broken = [t for t in _local_links(path) if not (path.parent / t).exists()]
    assert not broken, f"{path.relative_to(REPO)} links to missing files: {broken}"


@pytest.mark.parametrize("folder", sorted(INDEXES))
def test_every_note_is_listed_in_its_folders_index(folder):
    index = (DOCS / folder / INDEXES[folder]).resolve()
    listed = {(index.parent / t).resolve() for t in _local_links(index)}
    missing = [p.name for p in _notes(folder) if p.resolve() != index and p.resolve() not in listed]
    assert not missing, f"{index.relative_to(REPO)} does not list: {missing}"


@pytest.mark.parametrize("folder", sorted(FRONT_MATTER))
def test_notes_carry_their_front_matter(folder):
    kind, keys = FRONT_MATTER[folder]
    index = INDEXES.get(folder)
    problems = []
    for p in _notes(folder):
        if p.name == index:
            continue
        fm = _front_matter(p)
        if fm is None:
            problems.append(f"{p.name}: no front matter")
            continue
        if fm.get("type") != kind:
            problems.append(f"{p.name}: type is {fm.get('type')!r}, not {kind!r}")
        problems += [f"{p.name}: no {k!r}" for k in keys if not fm.get(k)]
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("folder", NO_WIKILINKS)
def test_current_notes_use_markdown_links_not_wikilinks(folder):
    offenders = [p.name for p in _notes(folder) if "[[" in _prose(p.read_text(encoding="utf-8"))]
    assert not offenders, f"wikilinks (use [text](path.md), so links work on GitHub): {offenders}"


def test_decisions_are_numbered_and_the_index_agrees_with_each_note():
    rows = {}
    for line in (DOCS / "Decisions" / "Decisions.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| \[(\d{4})\]\(([^)]+)\) \| ([^|]+) \| ([^|]+) \|", line)
        if m:
            rows[m.group(1)] = (m.group(2), m.group(4).strip())
    notes = [p for p in _notes("Decisions") if p.name != "Decisions.md"]
    numbers = [p.name[:4] for p in notes]
    assert numbers == [f"{i:04d}" for i in range(1, len(notes) + 1)], "decision numbers have a gap or a repeat"
    for p in notes:
        num = p.name[:4]
        assert num in rows, f"Decisions.md has no row for {p.name}"
        link, status = rows[num]
        assert link == p.name, f"Decisions.md row {num} links to {link}, not {p.name}"
        fm_status = str(_front_matter(p)["status"])
        assert status.startswith(fm_status), (
            f"{p.name} says status {fm_status!r} but Decisions.md says {status!r}")
        title = p.read_text(encoding="utf-8").split("\n# ", 1)[1].splitlines()[0]
        assert title.startswith(f"{num}:"), f"{p.name}'s title should start '{num}:'"


def test_journal_names_carry_their_date():
    for p in _notes("Journal"):
        if p.name == "Journal.md":
            continue
        assert re.match(r"\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md$", p.name), f"{p.name}: name it YYYY-MM-DD-short-title.md"
        assert str(_front_matter(p)["date"]) == p.name[:10], f"{p.name}: its date differs from its name"


def test_every_readme_pointer_is_hidden_from_obsidian():
    ignored = set(json.loads((DOCS / ".obsidian" / "app.json").read_text(encoding="utf-8"))["userIgnoreFilters"])
    readmes = {p.relative_to(DOCS).as_posix() for p in DOCS.rglob("README.md") if ".obsidian" not in p.parts}
    assert readmes <= ignored, f"add to userIgnoreFilters in docs/.obsidian/app.json: {sorted(readmes - ignored)}"
    for folder in ("Decisions", "Journal", "Findings", "Plays", "Concepts", "Archive"):
        assert (DOCS / folder / "README.md").is_file(), f"docs/{folder}/ needs its one-line README.md pointer"


# --- what Claude reads every session (decision 0020) ---

LIMITS = {"CLAUDE.md": 350, "docs/CLAUDE.md": 400}

# Moving one of these out of the page that is always read would lose it in practice.
HARD_RULES = [
    "Never commit NFL footage, frames or diagnostic images. Pasted images go to `docs/_attachments/`, which is gitignored.",
    "Never print or commit secrets: the Roboflow key, the NFL login and the Kaggle token.",
    "Everything runs locally on this PC (RTX 2060, 12 GB). No PACE, no SLURM.",
    "Commit/push via PR unasked; merge/force-push only when asked.",
    "Don't run `pip install -e .` in the two pipeline environments (`nflgsplat`, NumPy 2; `smplx312`, NumPy 1.26). "
    "The project pins NumPy below 2.",
    "Fail loudly with a pointer to the fix; no silent fallbacks.",
    "A correction must beat what it corrects, measured, before it is applied.",
    "Never write a machine path into code.",
    "Secrets never go in `local.yaml` or `remote.yaml`.",
]


def _words(path: str) -> str:
    return " ".join((REPO / path).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("path, limit", LIMITS.items())
def test_the_pages_claude_always_reads_stay_short(path, limit):
    n = len(_words(path).split())
    assert n <= limit, f"{path} has {n} words, over {limit}: move what most sessions don't need to docs/Reference/"


@pytest.mark.parametrize("rule", HARD_RULES)
def test_the_hard_rules_stay_on_the_page_claude_always_reads(rule):
    assert rule in _words("CLAUDE.md"), f"CLAUDE.md no longer says: {rule}"


def test_the_note_rules_can_be_found_and_are_hidden_from_obsidian():
    """docs/CLAUDE.md loads by itself only when a file there is opened with the file tools."""
    assert "docs/CLAUDE.md" in _local_links(REPO / "CLAUDE.md")
    ignored = json.loads((DOCS / ".obsidian" / "app.json").read_text(encoding="utf-8"))["userIgnoreFilters"]
    assert "CLAUDE.md" in ignored


def test_every_reference_page_is_listed_on_home():
    listed = {(DOCS / t).resolve() for t in _local_links(DOCS / "Home.md")}
    missing = [p.name for p in _notes("Reference") if p.resolve() not in listed]
    assert not missing, f"docs/Home.md does not list: {missing}"


# --- small findings, and nothing lost (decision 0021) ---

FINDINGS = DOCS / "Findings"
SUBJECTS = sorted(p.name for p in FINDINGS.iterdir() if p.is_dir())
ORIGINALS = sorted(p for p in (DOCS / "Archive" / "findings-2026-09").glob("*.md") if p.stem != "Findings-index")
MAX_WORDS = 1600


@pytest.mark.parametrize("subject", SUBJECTS)
def test_every_finding_is_in_its_subjects_index(subject):
    index = FINDINGS / f"{subject}.md"
    listed = {(index.parent / t).resolve() for t in _local_links(index)}
    missing = [p.name for p in (FINDINGS / subject).glob("*.md") if p.resolve() not in listed]
    assert not missing, f"{index.name} does not list: {missing}"


@pytest.mark.parametrize("subject", SUBJECTS)
def test_findings_are_small_dated_notes(subject):
    problems = []
    for p in (FINDINGS / subject).glob("*.md"):
        fm = _front_matter(p) or {}
        if fm.get("type") != "findings" or fm.get("subject") != subject or not fm.get("date"):
            problems.append(f"{p.name}: front matter needs type: findings, date, and subject: {subject}")
        if p.name != f"{subject}-did-not-work.md" and not re.match(r"\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md$", p.name):
            problems.append(f"{p.name}: name it YYYY-MM-DD-short-title.md")
        n = len(p.read_text(encoding="utf-8").split())
        if n > MAX_WORDS:
            problems.append(f"{p.name}: {n} words, over {MAX_WORDS}: split it")
    assert not problems, "\n".join(problems)


def _lines(text: str) -> Counter:
    """Every line of the moved text, whatever note it is in now."""
    return Counter(x.rstrip() for x in text.splitlines() if x.strip())


def _moved_text() -> Counter:
    notes = (p.read_text(encoding="utf-8") for s in SUBJECTS for p in (FINDINGS / s).glob("*.md"))
    return sum((_lines(t) for t in notes), Counter())


@pytest.mark.parametrize("original", [p for p in ORIGINALS], ids=lambda p: p.stem)
def test_no_line_of_the_old_findings_was_lost(original):
    """The trial and error is the point: notes may be split or refiled, never thinned."""
    text = original.read_text(encoding="utf-8")
    lost = _lines(text[text.index("\n## "):]) - _moved_text()
    assert not lost, f"{len(lost)} lines of {original.name} are in no finding, e.g. {list(lost)[:3]}"


def test_there_are_originals_to_compare_with():
    assert len(ORIGINALS) == 9


def test_every_archived_spec_and_plan_says_what_was_learned():
    folder = DOCS / "Archive" / "specs-and-plans"
    linked = {(p.parent / t).resolve() for p in (FINDINGS / "calibration-attempts").glob("*.md") for t in _local_links(p)}
    linked |= {(FINDINGS / t).resolve() for t in _local_links(FINDINGS / "calibration-attempts.md")}
    missing = [p.name for p in folder.glob("*.md") if p.resolve() not in linked]
    assert not missing, f"write a findings note on what these tried, measured and taught: {missing}"
    for p in (FINDINGS / "calibration-attempts").glob("2*.md"):
        text = p.read_text(encoding="utf-8")
        for part in ("## Tried", "## Measured", "## Learned", "## In the code today"):
            assert part in text, f"{p.name} has no {part!r}"
