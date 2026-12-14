# Frontend state ownership

## Plan

Identify one owner for each changed value or transition. Check `package.json` and
`src/shared/` for the relevant implementation. If an approved tool or module is
missing, flag the prerequisite in the plan rather than copying a workaround from
a synthetic screen. New dependencies require a Tier 3 PR.

## Implement

- **Server data:** use TanStack Query over the typed client in `src/api/`. Derive
  request status from the query or mutation. Avoid a second copy of the response
  or a parallel set of loading and error flags in the view.
- **Forms:** use the shared form module for fields and validation. Keep unsaved edits
  separate from the last server response.
- **Presentation:** keep transient choices and simple event handlers local. Derive
  labels, visibility and enabled actions from the owning state.
- **Mission progression:** views send events to the XState session runner. The
  machine decides whether a failed attempt leads to retry or reveal. For transition
  changes, update [the chart](../docs/04-statecharts.md#1-kid-mission-loop-f-010-f-011-f-012-f-013-f-014-f-015)
  first and cover reachable transitions with PBT-016.

## Review

Trace a changed action through failure, retry and reload. Who restores the session,
interprets the response and chooses the next screen? If the view coordinates all
three, identify the misplaced decision and the owner that should handle it.

`knowdom check` runs [ESLint](eslint.config.mjs) and its [fixtures](tools/frontend-rules.test.mjs).
Feature JSX/TSX files are views: keep runtime API imports and browser storage in
non-view modules. Mission views consume the runner rather than creating machines,
actors or reducers. Lint cannot prove transition correctness; check the affected F-ID flow.
