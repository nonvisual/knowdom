# M1.07 — Artifact lifecycle model checking

[Issue #24](https://github.com/nonvisual/knowdom/issues/24) · F-001 / F-026 · Tier 3

Implement the bounded TLC model approved in [ADR-005](../03-system-design.md#adr-005--tlc-scope-two-core-specs-honestly-framed) against the [artifact statechart](../04-statecharts.md#2-artifact-pipeline-f-001-f-002-f-020-f-026--tla-specified). The dependency, #20, already provides the CLI and CI workflow.

| Acceptance criterion | Model and evidence |
| --- | --- |
| Confirmation gates gaps, plans and first practice | Model usable and correctable drafts, incomplete drafts, a separate confirmation receipt, and distinct derived-output transitions. Check the relationship between receipt and outputs in every reachable state. |
| Retries and replays do not duplicate work | Use two capture slots and two possible hashes, atomic admission by hash, and independent gap, plan and abstract reward markers. Keep the canonical hash after photo deletion or discard. Model re-delivery across phases and a bounded extraction retry budget. |
| Deletion and stale-worker rejection | Advance a bounded clock across the seven-day upload deadline and one-day post-disposition cleanup deadline. Check raw-data deletion, immediate duplicate cleanup, terminal erasure, and rejection of older extraction tickets. |
| CI fails on a broken invariant and retains valid output | Run the valid config as an ordinary failing-on-error CI step. Separately remove the current-ticket check in a negative config and require TLC to report the named invariant violation and a behavior trace. Retain both logs. |

Use the `knowdom tlc` entry point locally and in CI with a pinned TLC release. The model
includes one family, discrete days, synthetic hashes, and an abstract reward event;
it has no image contents, runtime worker, database, or ledger. Deletion deadlines are
checked at the modeled sweep boundary. The eventual worker still needs its own
Postgres race tests for expiry and erasure.
