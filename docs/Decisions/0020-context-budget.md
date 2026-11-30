---
type: decision
status: accepted
date: 2026-11-30
---

# 0020: A short CLAUDE.md, and rules for when to write notes

## Context

The owner asked for a framework that shortens `CLAUDE.md`, moves the rest to
other pages, and says when a note is worth writing, to use fewer tokens. `CLAUDE.md`
was 793 words, read every session; 39 % of them were rules for notes. The Findings
hold about 110,000 words (`rulers.md` alone 30,500), with no rule on how to read them.

## Decision

Chosen by the owner on 2026-11-30:

- `CLAUDE.md` holds only what most sessions need and what does harm if missed, in
  350 words. Every hard rule stays there.
- The rules for notes are in `docs/CLAUDE.md`, in 400 words.
- Settings and plugins are Reference pages.
- A long note is searched, and only its section read.
- A note is written only in the cases listed in `docs/CLAUDE.md`.

Considered: Reference pages for everything (must be remembered), and skills (each
adds its description to every session).

## Consequences

- A probe showed that `docs/CLAUDE.md` loads by itself when a file in `docs/` is
  opened with the file-reading tool. A shell `cat` did not load it, so `CLAUDE.md`
  also says to read it.
- `tests/test_docs_vault.py` fails if either page grows past its limit or a hard
  rule leaves `CLAUDE.md`.
- The old Findings are not split. The tokens saved are not measured.

## Related

- **Concepts:** none directly (how notes are kept).
- **Decisions:** [0004: `docs/` is an Obsidian vault that extends the existing folders](0004-docs-vault-structure.md)
