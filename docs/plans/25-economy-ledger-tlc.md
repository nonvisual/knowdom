# #25 — Model ledger safety in TLC (F-024)

Implement the bounded safety check approved by [ADR-005](../03-system-design.md#adr-005--tla-scope-two-core-specs-honestly-framed) and the [ledger statechart](../04-statecharts.md#3-economy-ledger-f-024--tla-specified). #24 is merged and supplies the TLC runner, CI job, and artifact lifecycle model.

| Acceptance criterion | Implementation and proof |
| --- | --- |
| Both specs run through `knowdom tlc` | Extend the existing CLI and CI run to check both positive configs and retain their output. Preserve the existing stale-ticket negative run. |
| Ledger protects balance, uniqueness and caps, and counts the starter grant once | Derive balance and cumulative totals from an append-only per-kid ledger. Explore keyed retries, bounded reward amounts across two days, affordable catalog spends and capped compensation. Check invariants over the resulting entries. Model the documented +100 onboarding grant as an earn entry, counted once in cumulative earnings. |
| Publish TLC output and detect a deliberate violation | Check a second ledger config that bypasses reward deduplication. CI requires TLC exit 12, the named uniqueness violation and a behavior trace; retain all logs for the tested SHA. |

Model bounds are synthetic except for the documented starter amount. The two
days and shared cap are sufficient to exercise daily-cap pressure and rollover.
The model abstracts validated policy amounts, catalog prices and approved dispute
remediation inputs. No runtime policy, endpoint or UI changes are needed.

Tier 3 (`specs/` and CI). Run `knowdom check`, both positive models, and both
negative cases; request independent review and human approval.
