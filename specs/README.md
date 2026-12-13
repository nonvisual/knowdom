# Artifact lifecycle (F-001 / F-026)

From the repository root, use Java 21 and the
[TLC v1.8.0 jar](https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar).
The verification workflow checks the jar's SHA-256 before running it.

```sh
export KNOWDOM_TLA2TOOLS_JAR=/absolute/path/to/tla2tools.jar
uv run --locked knowdom tlc
uv run --locked knowdom tlc --negative
```

The second command should exit 12. It lets an older issued ticket commit
after a repair has started, and TLC prints a `CurrentDraftTicket` counterexample.
Both commands preserve TLC's exit status. CI archives the valid run and the
counterexample in `artifact-pipeline-tlc-<head SHA>`.

| [Statechart §2](../docs/04-statecharts.md#2-artifact-pipeline-f-001-f-002-f-020-f-026--tla-specified) | TLC checks |
| --- | --- |
| Only a usable or successfully corrected review yields confirmation; no gaps, plan, first mission or reward without it | `ValidTransitions`, `ConfirmationGatesPractice` |
| Identical content cannot become a new artifact; replays cannot duplicate derived effects | `ReplayIsIdempotent` |
| Duplicate bytes are removed at intake; photos and raw drafts are gone by the retention deadlines; retry cannot extend the upload deadline | `RetentionDeadlines`, `ValidTransitions` |
| Older attempts cannot commit; expiry, discard and family erasure cannot be undone by late work | `CurrentDraftTicket`, `BoundedRetries`, `ErasureIsTerminal`, `ValidTransitions` |

The first capture fixes day zero and the first hash (renaming either changes
no behavior). A second capture uses the same or different bytes and may arrive
through day eight, so replays can land before or after the first capture expires.
The clock runs through the last possible absolute upload deadline. Hash reservation
and duplicate rejection are atomic at intake; the duplicate slot records only the
rejection, not another stored artifact. A retake is discard followed by a
new capture. The two retries share one budget across repair and transient failure.

`Confirmed` plus the gap and plan counters represents `GapsComputed` and
`MissionPlanUpdated`. `PhotoDeleted` is represented independently of those
outputs so cleanup can run before or after processing. An early purge is possible;
advancing across a deadline includes the sweep. The model remembers issued
tickets even after family erasure solely to express late delivery. Repeated
derivation calls use the same markers, and the reward counter represents one
possible effect of the first mission. Ledger rules, notification delivery, image
processing and runtime races are outside this model. Terminal states may
quiesce; this is a bounded safety check with no liveness claim. Postgres race
tests must still verify the eventual worker's expiry and erasure behavior.
