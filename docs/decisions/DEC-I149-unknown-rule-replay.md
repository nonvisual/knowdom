# DEC-I149-unknown-rule-replay — Preserve matching retries after rollback

2026-12-17 · Vladimir Fux · [#149](https://github.com/nonvisual/knowdom/issues/149) · [PR #150](https://github.com/nonvisual/knowdom/pull/150)

After rollback a reader may not recognize the frozen rule of a saved
attempt. Instead of rejecting every retry or guessing a normalization rule,
return the persisted verdict for the same scoped exercise and phase when
the submitted string exactly matches the stored answer. This applies to
both the original request key and a new key for the same phase. Different
spellings cannot establish equivalence without the rule.

Reject conflicts and fresh unsupported submissions. Never regrade or repeat
progress or reward effects. This preserves recoverable results across a lost
response while keeping new grading limited to supported versions.
