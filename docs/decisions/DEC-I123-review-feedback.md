# DEC-I123-review-feedback — Reduce repeated review work

2026-12-15 · Vladimir Fux · [#123](https://github.com/nonvisual/knowdom/issues/123)

The ten-PR retrospective found repeated renumbering, narrow fixes, synthetic
fixtures missing real failures and repeated reconstruction of CI evidence.
The maintainer requested all proposed improvements. Instead of centrally
reserving sequential numbers, use issue-scoped records and generate the index
outside version control. Preserve historical links. This supersedes the
sequential allocation convention.

Instead of reusing verdicts or adding coordinator polling, supply a compact
CI evidence package and previous-review delta, require comprehensive first
reviews, real-boundary proof and class-wide repairs, and resume one issue from
its handoff. Track the next ten PRs. Verify controller handoff in isolation;
live provisioning remains subject to DEC-043. New records require human review,
and every head still requires independent verification.
