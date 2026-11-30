---
type: reference
date: 2026-11-30
---

# Claude Code plugins

`.claude/settings.json` enables the project's plugins, so any machine that opens
the repo is offered the same set:

- From `claude-plugins-official`: context7, github, claude-md-management,
  commit-commands, feature-dev, hookify, pyright-lsp, superpowers.
- From `knowledge-work-plugins`: data, design, engineering.

pyright-lsp needs the `pyright` language server on PATH (`pip install pyright`
in the venv). Personal overrides go in `.claude/settings.local.json`, which git
ignores.
