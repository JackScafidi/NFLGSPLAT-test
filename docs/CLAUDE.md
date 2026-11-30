# Rules for notes

## When to write one

| What happened | Where it goes |
| --- | --- |
| The owner chose between real options | `Decisions/`: what, why, what it rules out |
| Something was measured, tried, learned or lost | `Findings/<subject>/`: the result in two lines, then the detail. Failures count too |
| A step someone will repeat | `Reference/`: edit the existing page |
| The overall state changed | `STATE.md`, or a concept's "Today": replace the old line |
| A session ends with work unfinished or unproven | `Journal/`: at most 200 words, linking to the rest |
| Facts about one play | `Plays/` |
| A design or plan the owner asked to keep | `Superpowers/specs/`, `Superpowers/plans/` |
| A spec or plan is finished | Move it to `Archive/specs-and-plans/`, with a finding: tried, measured, learned, in the code today |
| Git, the code or a test already shows it | **No note** |

Look for a note to update before adding one. Keep each fact in one place. When a change makes a line false, fix that line in the same commit.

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
  (`Specs-and-plans.md` for `Superpowers/`, `<subject>.md` for a finding, `Home.md`
  for `Reference/`).
- A decision is never rewritten to say something else. A new one supersedes it,
  and both say so in `status`.
- Findings are one result each, up to 1,600 words, named by date. Moved ones stay
  word for word. When one is withdrawn, put a "Corrected later" line at its top, and
  add failures to `<subject>-did-not-work.md`.
- A new folder needs an index, and a one-line `README.md` pointing at it that is in
  `userIgnoreFilters` (`docs/.obsidian/app.json`).

After editing notes, run `pytest tests/test_docs_vault.py -q`. It cannot check that
a note is true.
