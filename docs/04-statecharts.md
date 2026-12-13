# Statecharts

Status: v1.0. User-visible state machines of record. The session runner implements
these (XState); PBT asserts the implementation reaches only states and transitions in
these charts; PRs that change state first change this file.

## 1. Kid mission loop (F-010, F-011, F-012, F-013, F-014, F-015)

```mermaid
stateDiagram-v2
    [*] --> KidPinEntry
    KidPinEntry --> KingdomHome : PIN ok
    KidPinEntry --> KidPinEntry : PIN wrong (count++, lockout after 5)
    KingdomHome --> MissionBriefing : start default mission or optional extra
    MissionBriefing --> WarmUp : begin with due topics
    MissionBriefing --> Practice : placement or no warm-up due
    WarmUp --> ExercisePrompt
    ExercisePrompt --> VerdictPending : answer submitted
    VerdictPending --> VerdictCorrect : checker ok
    VerdictPending --> VerdictIncorrect : checker fail
    VerdictCorrect --> ExercisePrompt : next exercise
    VerdictIncorrect --> RetryWithHint : first failure
    RetryWithHint --> VerdictCorrect : retry ok
    RetryWithHint --> Reveal : retry fail
    Reveal --> ExercisePrompt : next exercise
    WarmUp --> Practice : warm-up block done
    ExercisePrompt --> Practice : block transitions (fixed per mission plan)
    Practice --> ExercisePrompt : next practice or placement exercise
    VerdictCorrect --> MissionComplete : final exercise resolved
    Reveal --> MissionComplete : final exercise resolved
    MissionComplete --> KingdomHome : no grant due (extra mission remains available)
    MissionComplete --> RewardMoment : coins granted (ledger entry)
    RewardMoment --> KingdomHome
    KingdomHome --> KidPinEntry : lock (idle timeout / explicit)
    ExercisePrompt --> KidPinEntry : app closed mid-mission (mission resumable, stable per day)
```

Invariants:

- The default mission is deterministic for (kid, date). The kid may start additional
  bounded missions after completing the previous mission; each has a distinct
  (kid, date, sequence) identity and re-entry resumes it without regeneration.
  At most one mission is active per kid at a time; per-mission workload caps and
  daily economy caps apply across the sequence.
- No verdict is ever displayed without a persisted `ExerciseAttempt` and verifier trace.
- The Report Verdict control is reachable in `VerdictCorrect`, `VerdictIncorrect`,
  `RetryWithHint`, and `Reveal` states (disputing a correct verdict is allowed — a wrong
  "right" is also an escape).
- Coins animate only after the ledger entry is committed (the animation never precedes
  the write).
- Warm-up block contains only FSRS-due topics; practice contains only open-gap topics
  and prerequisite topics plus validated reflection recaps (F-031). Day-one
  placement and gapless mixed review draw from the verified exercise pool. All
  paths enforce the per-mission workload cap and keep topics unique within each
  mission. Extra missions may revisit previously practiced topics.

## 2. Artifact pipeline (F-001, F-002, F-020, F-026) — TLA+-specified

```mermaid
stateDiagram-v2
    [*] --> Uploaded : photo received, EXIF stripped, hash recorded
    Uploaded --> ExtractionQueued : dedupe check passed
    Uploaded --> RejectedDuplicate : hash exists, delete received bytes immediately
    RejectedDuplicate --> [*]
    ExtractionQueued --> Extracting : job started
    Extracting --> Extracting : repair retry (<= 2)
    Extracting --> ExtractionFailed : schema invalid after retries
    Extracting --> DraftReady : schema-valid draft
    DraftReady --> AwaitingParentReview : parent notified
    AwaitingParentReview --> Confirmed : parent confirms/corrects
    AwaitingParentReview --> Discarded : parent rejects or review expires after 7 days
    Discarded --> Discarded : notify parent on expiry, once
    Confirmed --> GapsComputed : deterministic gap + prereq analysis
    GapsComputed --> MissionPlanUpdated
    ExtractionFailed --> AwaitingRetry : transient failure and retry budget available
    ExtractionFailed --> Discarded : terminal failure, surface manual entry
    AwaitingRetry --> Extracting
    Confirmed --> PhotoDeleted : retention job
    Discarded --> PhotoDeleted
    PhotoDeleted --> [*]
    MissionPlanUpdated --> [*] : photo bytes deletion scheduled (retention deadline)
```

Invariants (checked by TLC in `specs/ArtifactPipeline.tla`, mirrored by Hypothesis):

- Artifact-derived exercises and gaps require recorded confirmation of the source. Placement and manual-entry practice can proceed without a photo.
- Re-ingesting the same content hash creates no second artifact, no second gaps, and
  never re-grants coins (idempotency under retry and crash at every state).
- Delete photo bytes and raw drafts within 24 hours of confirmation or discard.
  Delete rejected duplicates immediately and auto-discard reviews at seven days.
  PBT-006 checks that every draft item references the active taxonomy.
- `ExtractionFailed` after final retry surfaces to the parent as manual entry, never as
  silent loss.

## 3. Economy ledger (F-024) — TLA+-specified

```mermaid
stateDiagram-v2
    [*] --> Proposed : rule fired (attempt/mission/streak or future purchase)
    Proposed --> Applied : transaction committed
    Applied --> Compensated : overturn remediation (refund entries only)
    Proposed --> Rejected : idempotency key already seen
    Rejected --> [*]
    Applied --> [*]
    Compensated --> [*]
```

Event rules (the statechart is deliberately trivial; the *invariants* carry the weight):

- Earn events: effort (first-try correct, retry correct, mission complete, streak),
  revisits (warm-up completion, overdue-topic bonus), and verified performance
  (parent-confirmed test milestones, mastery improvement deltas — improvement earns
  more than level). Every amount is bounded by the active validated RewardPolicy;
  hard daily earn caps are enforced at the ledger.
- RewardPolicy versions are bounded: per-event min/max, max adjustment delta, no
  negative amounts; LLM-proposed adjustments must pass the deterministic bounds
  validator before a version exists. The ledger executes versions, never proposals.
- Every entry carries an idempotency key `cause:id`; duplicate application is
  structurally impossible (`Rejected`).
- `balance(kid) >= 0` at all times; `cumulative_spend <= cumulative_earn`. The initial grant is an earn entry counted once.
- Remediation after an overturned dispute only appends compensating entries; history is
  never rewritten (event-sourced). Negative compensation is capped at the current balance.
- v1 exposes earning and treasury. The future spend transition requires a catalog
  item at its server-side price.

## 4. Verdict dispute lifecycle (F-014, F-028; F-006 later)

```mermaid
stateDiagram-v2
    [*] --> Open : Report Verdict pressed (context frozen, reason recorded)
    Open --> ReAdjudicating : immediate, in-process
    ReAdjudicating --> Overturned : symbolic equivalence says kid was right (escape)
    ReAdjudicating --> MaintainerReview : unresolved by re-adjudication
    MaintainerReview --> Overturned : maintainer decides verdict was wrong
    MaintainerReview --> ClosedUpheld : maintainer upholds and corpus entry exists
    Overturned --> Remediation
    Remediation --> ClosedOverturned : attempt corrected, mastery recomputed, ledger compensated, passing regression exists
    ClosedOverturned --> [*] : regression corpus case recorded
    ClosedUpheld --> [*] : corpus stability entry
```

Invariants:

- The parent is never a required actor in any dispute transition — no parent-facing
  triage queue exists; parents see disputes read-only at most.
- Only deterministic re-adjudication or a human maintainer can overturn. Future
  F-006 LLM classification is not part of the MVP and can never reach an
  `Overturned` state (AGENTS.md rule 1: LLM output never mutates state).
- A dispute can only be closed as `ClosedOverturned` if a regression test referencing
  the dispute ID exists in the corpus and passes (CI checks the reference).
- `Open` freezes the full context (exercise payload, answer key, verifier trace,
  attempt); later edits to the exercise cannot invalidate the case.
- The MVP pipeline executes closure after maintainer review and recording the corpus case.
- Disputes are rate-limited per kid (cap on open cases and temporary cooldown after three dismissed cases) — cheap to file, impossible
  to farm: overturns are decided by math or a maintainer, never by insistence.
- Every overturn increments the verifier escape rate and must produce its corpus entry
  within 48h (maintainer process KPI, docs/06).
- Kid-visible remediation: the next session opens with a corrected-verdict notice —
  the app apologizes to the child in words the child reads.

## 5. Insights: reflection proposals and weekly digests (F-031, F-032)

```mermaid
stateDiagram-v2
    [*] --> Proposed : reflection job runs (LLM, closed-set prompt)
    Proposed --> Validated : closed-set + DAG-relevance + workload checks all pass
    Proposed --> Rejected : any check fails
    Validated --> Consumed : next mission assembly uses it
    Validated --> Superseded : a newer proposal validated
    Rejected --> [*]
    Consumed --> [*]
    Superseded --> [*]
```

Invariants:

- Validation is all-or-nothing per proposal: a partially valid proposal is rejected,
  never partially applied.
- At most one validated proposal (the latest) influences any mission; with no valid
  proposal, the deterministic FSRS+DAG plan runs unchanged.
- Weekly digests: every figure (points, mastery deltas, counts) renders from
  deterministic templates over the stored structured snapshot; LLM prose contains no
  digits, links, or markup; both locales render; the snapshot is kept as the audit
  trail so the digest is recomputable without the model.
