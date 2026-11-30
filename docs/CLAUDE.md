# Rules for notes

## When to write one

| What happened | Where it goes |
| --- | --- |
| The owner chose between real options | `Decisions/`: what, why, what it rules out |
| Something was measured, or tried and failed | `Findings/`: the result in two lines, then the detail |
| A step someone will repeat | `Reference/`: edit the existing page |
| The overall state changed | `STATE.md`, or a concept's "Today": replace the old line |
| A session ends with work unfinished or unproven | `Journal/`: at most 200 words, linking to the rest |
| Facts about one play | `Plays/` |
| A design or plan the owner asked to keep | `Superpowers/specs/`, `Superpowers/plans/` |
| One durable fact for later sessions | `Agent-context/` |
| Git, the code or a test already shows it | **No note** |

Look for a note to update before adding one. Keep each fact in one place and
link to it. When a change makes a line false, fix that line in the same commit.

## Form

- Start from `Templates/`, with front matter: `type`, `date`, and `status` where
  it applies.
- Names: decisions `NNNN-short-title.md` (next free number); journal, specs and
  plans `YYYY-MM-DD-short-title.md` (specs end `-design`); plays
  `<away>-at-<home>-<season>-wk<N>-play-NNN.md`.
- Markdown links (`[text](relative/path.md)`), not wikilinks, so they work on
  GitHub.
- Measured results include numbers, units and the play they came from.
- New findings, decisions, plays and journal notes link the concepts they touch
  in a "Related" section. A new concept starts from `Templates/concept.md` and
  needs a row in `Concepts.md`.
- Add every new note to its folder's index: the note named after the folder
  (`Specs-and-plans.md` for `Superpowers/`, `MEMORY.md` for `Agent-context/`,
  `Home.md` for `Reference/`).
- A decision is never rewritten to say something else. A new one supersedes it,
  and both say so in `status`.
- Findings moved from HANDOFF.md stay word for word. New entries go at the end
  under a dated heading.
- A new folder needs an index, a one-line `README.md` pointing at it, and that
  README in `userIgnoreFilters` (`docs/.obsidian/app.json`).

`tests/test_docs_vault.py` checks links, indexes, front matter, decision
numbers, and the length of both `CLAUDE.md` files. It cannot check that a note
is true. After editing notes: `pytest tests/test_docs_vault.py -q`.
