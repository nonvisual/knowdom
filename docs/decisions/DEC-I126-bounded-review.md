# DEC-I126-bounded-review — Bound autonomous review and isolate issue work

2026-12-15 · Vladimir Fux · [#126](https://github.com/nonvisual/knowdom/issues/126)

PRs #120, #122 and #124 spent repeated rounds on related findings. Rather
than carry unrelated history, delegate every correction and retry indefinitely,
start fresh per issue, batch findings, prioritize regressions on recheck and
stop for direction after two unsuccessful reviews. The primary handles small
local corrections, superseding only the mandatory delegation of those fixes
in DEC-036 and DEC-037. Overlap independent checks and track unrelated CI
repairs separately to avoid expanding feature scope.

This bounds autonomous work at the cost of a possible maintainer handoff.
It preserves full independent review, required evidence and merge restrictions.
