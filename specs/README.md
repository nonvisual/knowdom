# Bounded TLC models

From the repository root, use Java 21 and the
[TLC v1.8.0 jar](https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar).
The verification workflow checks the jar's SHA-256 before running it.

```sh
export KNOWDOM_TLA2TOOLS_JAR=/absolute/path/to/tla2tools.jar
uv run --locked knowdom tlc
uv run --locked knowdom tlc --negative
uv run --locked knowdom tlc --negative ledger
uv run --locked knowdom tlc --negative compensation
```

The default command checks both specs. Each `--negative` run should exit 12
and print a trace: the artifact mutation allows an older ticket to commit after
repair starts (`CurrentDraftTicket`); the ledger mutation allows a duplicate
reward to append (`UniqueCauses`), and the compensation mutation debits the
full request even when it exceeds the balance (`CompensationCapped`). CI
archives the results in `tlc-<head SHA>`.

## Artifact lifecycle (F-001 / F-026)

| [Statechart §2](../docs/04-statecharts.md#2-artifact-pipeline-f-001-f-002-f-020-f-026--tla-specified) | TLC checks |
| --- | --- |
| Only a usable or successfully corrected review yields confirmation; no gaps, plan, first mission or reward without it | `ValidTransitions`, `ConfirmationGatesPractice` |
| Only discarded history releases a hash for a fresh capture; replays cannot duplicate derived effects | `ReplayIsIdempotent`, `ValidTransitions` |
| Duplicate bytes are removed at intake; photos and raw drafts are gone by the retention deadlines; retry cannot extend the upload deadline | `RetentionDeadlines`, `ValidTransitions` |
| Older attempts cannot commit; expiry, discard and family erasure cannot be undone by late work | `CurrentDraftTicket`, `BoundedRetries`, `ErasureIsTerminal`, `ValidTransitions` |

The first capture fixes hour zero and the first hash (renaming either changes
no behavior). A second capture uses the same or different bytes and may arrive
through hour eight, so a fresh request can land before or after the first capture expires.
The clock runs through the last possible absolute upload deadline. Hash reservation
and duplicate rejection are atomic at intake; the duplicate slot records only the
rejection, not another stored artifact. After discard, a new capture can reuse
the hash without changing the prior capture. A slot represents a distinct
request, so replays cannot allocate a new slot; the runtime tests check the
exact key-to-result mapping. The two automatic extraction retries share one
budget across repair and transient failure. A parent retry after terminal
failure starts a new bounded run with the same hash and upload deadline.

`Confirmed` plus the gap and plan counters represents `GapsComputed` and
`MissionPlanUpdated`. `PhotoDeleted` is represented independently of those
outputs so cleanup can run before or after processing. An early purge is possible.
TLC combines clock advance and the expiry sweep in one step. At runtime the
deadline can stop reads before the sweep commits, while the hash is still
reserved. The Postgres expiry-retry regression, not this model, verifies the
intermediate `409 duplicate_photo` for a fresh key. The model remembers issued
tickets even after family erasure solely to express late delivery. Repeated
derivation calls use the same markers, and the reward counter represents one
possible effect of the first mission. Ledger rules, notification delivery, image
processing and runtime races are outside this model. Terminal states may
quiesce; this is a bounded safety check with no liveness claim. Postgres race
tests must still verify the eventual worker's expiry and erasure behavior.

## Economy ledger (F-024)

| [Statechart §3](../docs/04-statecharts.md#3-economy-ledger-f-024--tla-specified) | TLC checks |
| --- | --- |
| Balance stays non-negative; spend never exceeds gross earnings | `NonNegativeBalance`, `SpendsCovered` |
| Replaying a `cause:id` does not append another entry; the onboarding grant counts once as an earn | `UniqueCauses`, `StarterGrantOnce` |
| Regular rewards obey per-event bounds and the hard daily earn cap | `RewardBounds`, `DailyEarnCap` |
| An approved remediation request may exceed the balance; the applied debit is limited to the pre-entry balance, preserving prior spends | `CompensationCapped`; the uncapped mutation produces an overdraw |
| Future spends use catalog prices | `CatalogPrices` |

This is one kid's append-only ledger. Onboarding appends the documented
100-coin grant before any other entry. Regular rewards have two distinct cause
IDs and synthetic amounts of 1–2 coins, with a shared cap of 3 per day over two
days. Daily totals count regular rewards as recorded, so compensation does not
erase earned history. A rejected/retried submission leaves the modeled state
unchanged. The small catalog prices (1 and 100) and one approved remediation
allow TLC to explore exact-balance spends and full, partial or zero compensation.
The model samples requests of 1, 2, and one coin more than the maximum possible
balance, independently of reward limits. How a dispute approves a requested
amount is outside the ledger; the invariant concerns the applied debit. Spend is
modeled for safety only; the M1 product exposes no spending path.

The model abstracts validated policy amounts and approved dispute inputs.
It checks safety within the finite config; it does not prove runtime policy
validation, Postgres transaction atomicity, or eventual processing.
