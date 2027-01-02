---
name: knowdom-navigation
description: Use for Knowdom code exploration, locating Python or TypeScript definitions and callers, or summarizing Git history with optional Serena and RTK.
---

In a trusted checkout, use the tools already configured for this workspace.
Do not install anything as part of a lookup.

- If Serena is connected, use `get_symbols_overview` on a known file,
  `find_symbol` with `relative_path` and `name_path_pattern` for a definition,
  or `find_referencing_symbols` with `relative_path` and `name_path` for callers.
  Start without bodies. Check generated, dynamic and cross-language references
  with targeted searches. Use normal file tools if Serena is unavailable.
- For a short history, use `git log --oneline -10`. When you need abbreviated
  commit bodies, run `python3 -m tools.agent_navigation log`. Use `status`
  or `diff` for a compact working tree preview. Without RTK the helper prints
  native Git summaries. Use `git diff --cached` separately for staged edits.
- Read the original diff before review. Run `knowdom` commands directly and
  preserve their exit codes and complete logs. Never pipe evidence through RTK.

See `docs/agent-tools.md` for setup, limits and rollback.
