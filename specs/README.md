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
uv run --locked knowdom tlc --daily safety
uv run --locked knowdom tlc --daily liveness
sh specs/check-daily-traces.sh
sh specs/check-kingdom-trace.sh
```

The default command checks all four specs, including both daily checks.
The [kingdom model](../docs/verification/kingdom-model.md) checks mission
timing, spending, unlocks and recovery. Its separate local trace check
requires a stale ranger order to violate `FreshOrders`.
Each `--negative` run should exit 12
and print a trace: the artifact mutation allows an older ticket to commit after
repair starts (`CurrentDraftTicket`); the ledger mutation allows a duplicate
reward to append (`UniqueCauses`), and the compensation mutation debits the
full request even when it exceeds the balance (`CompensationCapped`). CI
archives the six artifact, ledger and daily mutation results in `tlc-<head SHA>`. The three daily
practice counterexamples appear together in `daily-draft-traces.log`.

## Daily practice (F-011 through F-015)

The [Stage 1 contract](../docs/04-statecharts.md#1-kid-mission-loop-f-010-f-011-f-012-f-013-f-014-f-015)
changes which sources can start a lesson. `ArtifactPipeline` still checks
every school-derived path. Its `StartFirstMission` means the first mission
from an artifact. `DailyPractice` consumes `Confirmed` as the abstraction of
that reviewed, eligible source. `TopicsOnly` represents a discarded page
with a saved curriculum focus. Clearing the focus leaves the page discarded.
Neither state authorizes school-derived questions, assessments or grants.
A curriculum start needs no artifact.

| Behaviour | Check |
| --- | --- |
| The two slots do not wait for each other; a day off still offers a side | `Independent` / `CanStart`: the two starts are weakly fair; an upload and a schedule change to a day off are optional, and review and completion cannot run. A pending draft does not block either curriculum start. |
| No draft supplies a question, assessment or reward | `TrustedSources` checks each effect against frozen provenance. `FrozenHistory` checks eligibility before allocation. `check-daily-traces.sh` injects a draft separately at each boundary and requires exit 12, the named invariant and the corresponding draft field. |
| Switch, lock, resume, duplicate starts and late replies | `Join` returns the occupied slot's ID, and `Replay` returns a saved ID even after completion or rollover. `FrozenHistory` checks that neither writes work or changes the current selection. Switching or starting the other mission preserves every saved step. |
| Help before submission, guided retry and reveal | `FrozenHistory` preserves help without counting an answer. `SessionSafety` separates assisted and independent success and bounds attempts. |
| Automatic recovery after a curriculum reveal | `RecoverySafety` and `RecoveryHistory` check the saved slot sequence: one guided attempt with assistance, a fresh unassisted opportunity after guided success if space and an eligible question remain, familiar fallback without a loop, and normal worksheet progression. Pause and replay preserve resolved slots; recovery does not change length or add a completion grant. |
| Unfamiliar topic before answering | `Defer` replaces the representative curriculum prompt or stops. `FrozenHistory` clears help only for a replacement. `SessionSafety` prevents grading or granting completion on a stop. The PostgreSQL tests cover the calendar and parent confirmation rules. |
| The main is allocated once per scheduled day; future sides do not depend on it | `FrozenHistory` checks the schedule at main allocation and preserves the saved slot, length and source after edits. `SessionSafety` checks the single main per date, at most one open mission per slot, and no daily completion credit from a side. |
| Generated and worksheet sides share a slot; practice continues through the cap | The compact branch allocates successive six- and twelve-question generated sides or an eligible worksheet side. `SessionSafety` checks a single completion cause per mission and a shared 40-coin cap; `FrozenHistory` keeps paid amounts and completion records immutable. A zero payment does not close either slot to later practice. |
| Return on a later Berlin day | `FrozenHistory` changes only the phase of each open old mission to interrupted, independently of whether the other slot is open or finished. Both slots can start fresh on the next scheduled day; old results cannot be reopened. |

The model uses one child, two Berlin dates, and one representative final
question per mission. The detailed branch uses two mission IDs to cover
either start order, switching between separate prompts or retries, and
rollover. The compact branch allows four IDs and resolves each prompt
directly. It can start a main and three successive sides on the same day,
or leave both slots open at rollover and start both again the next day.
It seeds day one with 37 coins to reach partial and zero payments in short
traces. Six- and twelve-question sides use face values of 2 and 5 coins;
the main and worksheet examples use representative amounts. A completion
cause can have zero payment. The cap resets at the next Berlin date. Bonus
calculation, all worksheet classifications and exact workloads are runtime
concerns.

The model serializes commits from competing requests. It checks stable
mission identities, source labels and immutable results, not request-key
matching, conditional writes in Postgres, late network delivery in the
client, legacy migration, or calendar/time-zone conversion. The schedule
flag represents the current Berlin weekday, not how it was computed.
The main completion marker abstracts eligibility to advance curriculum
scheduling; it does not simulate per-skill FSRS or how side results inform
future practice. PBT-008 must compare plans with and without draft inputs.
Runtime checks must cover those boundaries, distinct verified questions,
focus/review quotas and estimates. The model does not promise that a child
returns or completes.

The recovery check is a separate branch of the same safety run, not a
cross-product with the calendar model. It uses one to four representative
slots to check a final reveal, guidance as the last slot, and a fresh try
with room left for fallback. It abstracts the retry stage as a final verdict
and topic pauses as replacement eligibility. It does not check the actual
selection of distinct verified questions, the pause calendar, grading,
parent history presentation or a two-week journey. Those need runtime evidence.

The trace script expects failure from each individual
`knowdom tlc --negative exercise`, `assessment` and `reward` run, and exits
successfully only when all three traces match.

## Artifact lifecycle (F-001 / F-026)

| [Statechart §2](../docs/04-statecharts.md#2-artifact-pipeline-f-001-f-002-f-020-f-026--tla-specified) | TLC checks |
| --- | --- |
| Only a usable or successfully corrected review yields confirmation; no artifact-derived gaps, plan, first mission or reward without it | `ValidTransitions`, `ConfirmationGatesPractice` |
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
