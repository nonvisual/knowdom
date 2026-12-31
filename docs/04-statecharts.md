# Statecharts

Stage 1 target contract; the worksheet app predates this change. The session runner implements
these (XState); PBT asserts the implementation reaches only states and transitions in
these charts; PRs that change state first change this file.

## 1. Kid mission loop (F-010, F-011, F-012, F-013, F-014, F-015)

For tablet setup, the parent issues a one-time code and the tablet exchanges it
for a remembered pairing. Pairing leads to `KidPinEntry`; a valid PIN opens a
child-only session. An idle or explicit lock ends that session without removing
the pairing or altering practice state. See [DEC-018](09-decision-log.md#dec-018--remember-the-tablet-lock-the-child-session)
for the synthetic M1 policy and cooldown.

```mermaid
stateDiagram-v2
    [*] --> KidPinEntry
    KidPinEntry --> KingdomHome : PIN ok, load today's status
    KidPinEntry --> KidPinEntry : PIN wrong (count++, lockout after 5)
    KingdomHome --> MissionBriefing : continue a saved main or side mission
    KingdomHome --> StartingPractice : start today's main mission if scheduled and not started
    KingdomHome --> StartingPractice : choose a side mission on any day if none is saved
    MissionBriefing --> WarmUp : begin with due topics
    MissionBriefing --> Practice : no warm-up due
    MissionBriefing --> ExercisePrompt : resume saved prompt and help
    MissionBriefing --> KingdomHome : pause to switch missions
    WarmUp --> ExercisePrompt
    ExercisePrompt --> ExercisePrompt : confirm or edit staged row
    ExercisePrompt --> KingdomHome : pause to switch missions
    ExercisePrompt --> HelpPending : hint or worked example
    ExercisePrompt --> DeferPending : class hasn't covered this topic, before first answer
    DeferPending --> ExercisePrompt : show saved replacement
    DeferPending --> DeferFailed : response lost
    DeferFailed --> DeferPending : repeat the same request
    DeferFailed --> MissionBriefing : reload saved progress
    DeferPending --> MissionBriefing : stale request, reload saved progress
    DeferPending --> KingdomHome : no alternative, stop without completion
    DeferPending --> KidPinEntry : lock or close
    HelpPending --> ExercisePrompt : assistance saved, show checked help
    HelpPending --> HelpPending : retry lost response with same key
    HelpPending --> KidPinEntry : lock or close
    ExercisePrompt --> VerdictPending : complete answer submitted
    VerdictPending --> SubmitFailed : reply lost
    SubmitFailed --> VerdictPending : repeat the frozen answer
    SubmitFailed --> MissionBriefing : reload progress for existing single-step work
    VerdictPending --> MissionBriefing : request conflicts with saved progress
    VerdictPending --> VerdictCorrect : checker ok
    VerdictPending --> VerdictIncorrect : first submission fails
    VerdictCorrect --> ExercisePrompt : next saved exercise, fresh unassisted try after guided success if room
    VerdictIncorrect --> RetryWithHint : first failure
    RetryWithHint --> RetryWithHint : confirm or edit staged row
    RetryWithHint --> KingdomHome : pause to switch missions
    RetryWithHint --> VerdictPending : complete retry submitted
    VerdictPending --> Reveal : retry fails
    Reveal --> ExercisePrompt : next saved exercise, automatic recovery for curriculum if room
    WarmUp --> Practice : warm-up block done
    ExercisePrompt --> Practice : block transitions (fixed per mission plan)
    Practice --> ExercisePrompt : next practice exercise
    VerdictCorrect --> MissionComplete : final exercise resolved
    Reveal --> MissionComplete : final exercise resolved
    MissionComplete --> RewardMoment : Dragon Ember entry committed
    MissionComplete --> KingdomHome : finish for today
    RewardMoment --> KingdomHome : finish for today
    StartingPractice --> MissionBriefing : start or replay returns active mission
    StartingPractice --> KingdomHome : closed replay; refresh current practice and balance
    StartingPractice --> StartFailed : request failed
    StartFailed --> StartingPractice : retry with the same choice and request key
    StartingPractice --> KingdomHome : choice unavailable, refresh choices
    KingdomHome --> KidPinEntry : lock (idle timeout / explicit)
    ExercisePrompt --> KidPinEntry : lock or close
    RetryWithHint --> KidPinEntry : lock or close
    VerdictPending --> KidPinEntry : lock or close
    MissionBriefing --> RetryWithHint : resume persisted first failure
```

Invariants:

- In main and generated side missions, the child can pause an unfamiliar
  topic before answering. Replace only unanswered work on that topic with
  verified alternatives. Keep resolved work and the original question count.
  Never score the skipped prompt, carry its help to a replacement or extend
  a pause on replay. If no topic remains, stop without a completion grant.
  Home still offers separately available worksheet practice. New parent
  confirmation and calendar expiry affect future lessons only.
- After consent, setup, pairing and PIN, the main and generated sides start
  with checked curriculum work even with no ready questions, upload, worker or model. A curriculum
  question has no school receipt. Optional parent focus does not confirm a
  worksheet. Only eligible, confirmed school evidence may affect selection,
  assessment or rewards. A correct confirmed item can seed Fresh.
- [DEC-I254](decisions/DEC-I254-main-and-side.md) gives the child two
  independent saved slots: one main and one side. The child can start either
  first, return home to switch, and resume either at its saved step. A side
  can run before, during or after the main, or on a day off. Starting or
  finishing either mission does not change the other. Each plan is
  deterministic for (kid, date, sequence) and its inputs; resuming does not
  generate it again.
- [Family plans](decisions/DEC-I267-family-plan.md) use every available day.
  At setup and later, parents preview a recommendation and can adjust it.
  Start at ten minutes within the family's limit. After two unfinished
  main missions among the last three on earlier days, suggest one shorter
  length. Only parent confirmation changes the plan.
  The main has 6, 12 or 18 questions
  and is offered once per scheduled Europe/Berlin day. There is no main on
  a day off. If both focus and review are available, use 4/2, 8/4 or 12/6
  focus/review slots.
  If more paused skills return than fit in their group, stagger their return
  across lessons; each starts with an easy question when it returns.
  Freeze the planned length and reward classification at start. Routine edits
  affect unstarted work, not a saved round or completion. Estimate the time left
  from saved progress on return; never stop a round on a timer.
- [Tutor-selected adventures](decisions/DEC-I268-tutor-adventures.md) let
  the child choose a fresh mix, familiar work based on independent success,
  new examples of earlier difficulties when
  there is relevant history, or available confirmed school practice. Side
  choices respect paused skills and do not change the parent's focus. Show
  the purpose, time and potential reward before starting. Generated sides
  offer 5 minutes (the default, six questions) or 10 minutes (twelve).
  All side completions, including worksheets, earn 5, 3, then 1 each
  subject to [the shared limit](kingdom.md).
- While a side mission is saved, offer resume rather than a replacement.
  The result offers two choices. Visiting the valley preserves the result.
  Finishing returns home, where the child can choose another side at either
  length, even after reaching the shared 40-coin Berlin completion-day cap
  or while an upload is pending. A stale result can refresh choices but
  cannot start unexpected work. Keep each result separate. Main completion
  stays visible through side practice; no side completes the day. A stopped
  main does not complete the day or create another main for that date.
- Same-day resume restores the saved exercise ID, step, assistance and retry
  phase independently for each mission, including legacy work.
  At the first visit on a later Europe/Berlin date, before accepting new work,
  close each old active mission as interrupted. Return to today's home. Keep
  its answers, help and earned progress; no grade for unanswered work, completion
  credit, catch-up workload or new grant for closing. An unavailable start clears the start
  key and refreshes home. If the refresh fails, retry the read before offering
  a new start.
- Concurrent start requests for the same slot share its active mission;
  concurrent starts for different slots can save both missions. A start
  replay returns its original mission even after completion or interruption.
  A closed replay refreshes the home
  screen. If the read fails, hide stale data and retry only the read. Postgres
  enforces unique sequence allocation and at most one active mission per slot.
  A retried submit returns
  the persisted verdict for (mission, exercise, phase) without a second attempt or
  ledger grant. Reject new answers or help for closed steps. A late reply
  cannot replace today's plan or the mission the child selected. Only the
  main advances the curriculum schedule (FSRS), at most once per skill on its
  original mission day. Side results can inform future practice without
  advancing that schedule.
  Worksheet links use frozen page provenance: a page is new the first mission
  that uses it. This classification no longer sets the award. Newly
  confirmed pages join the Fresh queue without altering active work.
  Ambiguous legacy page links do not count as use or establish a worksheet
  result; the next proven use gets new-page credit (DEC-045).
- Before an answer, persist help on the server for this step before showing
  it. A hint keeps the answer private; an example demonstrates the method.
  Neither submits an answer nor earns a grant. After a mistake, guide one
  retry, then show the solution and move on. Keep assisted and revealed
  outcomes distinct from independent success. Unreadable input is not a mistake.
- After a reveal in a main or generated side mission, use remaining
  slots for recovery without asking the child to choose. If there is a slot and
  an eligible easier related question, show it with checked guidance and record
  that help as assistance. If the child solves it and another slot is available,
  offer a fresh related question without guidance. The child can still ask for
  help or retry; success counts as independent only if it was unassisted.
  When related work is unavailable or the child still struggles in recovery,
  switch to familiar work rather than starting another recovery loop.
- Recovery replaces only unanswered curriculum work and never inserts a
  paused topic. It adds no questions or rewards, and has no effect on
  explicit worksheet rounds. For example, with two slots left after a reveal,
  the child can finish with the guided question and one fresh try. With no
  slots left, the reveal ends the round as usual. Save replacements and guidance
  with progress: a pause, resume or replay does not rerun recovery or count a
  second attempt or grant. Keep assisted, revealed and independent results
  distinct in the parent's practice history.
- In the [staged layout](15-staged-answers.md), track the active row and draft
  inside the prompt or retry. Confirming a valid entry unlocks the next row;
  editing a dependency invalidates the total. Only a complete submission
  enters `VerdictPending`. Keep the phase there: first failure goes to
  `VerdictIncorrect`, retry failure to `Reveal`, either success to
  `VerdictCorrect`. Discard drafts on lock; recover the persisted phase on resume.
  Split-division retry restores the persisted working with focus on the row
  named by the checker. If the reply is lost, the in-session recovery repeats
  the frozen answer before allowing edits; a conflict reloads saved progress.
- No verdict is ever displayed without a persisted `ExerciseAttempt` and verifier trace.
- The Report Verdict control is reachable in `VerdictCorrect`, `VerdictIncorrect`,
  `RetryWithHint`, and `Reveal` states (disputing a correct verdict is allowed — a wrong
  "right" is also an escape).
- Coins animate only after the ledger entry is committed (the animation never precedes
  the write).
- For confirmed worksheet sources, both [legacy recipes](17-worksheet-practice.md) produce exactly 12 distinct
  verified exercises. Fresh targets five mistakes and three correct examples
  from the oldest eight pending pages, two previously practised mistakes and
  two due reviews. Cover each selected pending page and carry overflow forward.
  Reinforcement targets six mistakes, two correct examples and four due
  reviews, all from previously practised pages. Fill shortages only from
  worksheets eligible for that mission, favouring mistakes. The same source
  restrictions apply to due-review substitutes. Each topic occupies at most
  one block, which can contain multiple exercises.
  A first artifact with one mapped topic yields 12 varied exercises on that
  confirmed topic (DEC-008), not one question or unrelated filler. Same-topic
  attempts retain separate verdicts and grants, without advancing FSRS.
  Side missions may revisit previously practised topics. Prerequisite drills
  and reflection recaps (F-031) are future work, not fallback sources.

## 2. Artifact pipeline (F-001, F-002, F-020, F-026) — TLA+-specified

```mermaid
stateDiagram-v2
    [*] --> Uploaded : photo received, EXIF stripped, hash recorded
    Uploaded --> ExtractionQueued : dedupe check passed
    Uploaded --> RejectedDuplicate : matching hash reserved in family, delete received bytes immediately
    Uploaded --> Discarded : upload+1 hour if enqueue stalls
    RejectedDuplicate --> [*]
    ExtractionQueued --> Extracting : job started
    ExtractionQueued --> Discarded : upload+1 hour, no result
    Extracting --> Extracting : repair retry (<= 2)
    Extracting --> Discarded : upload+1 hour, ignore late result
    Extracting --> ExtractionFailed : terminal failure after bounded retries
    Extracting --> AwaitingRetry : transient failure, retry budget available
    Extracting --> DraftReady : schema-valid draft (may be incomplete/uncertain)
    DraftReady --> AwaitingParentReview : parent notified
    DraftReady --> Discarded : upload+1 hour if notification stalls
    AwaitingParentReview --> Confirmed : confirm page with at least one usable included row
    AwaitingParentReview --> Discarded : save supported topics only and discard the page
    AwaitingParentReview --> Discarded : parent rejects, chooses retake, or upload+1 hour
    Discarded --> Discarded : notify parent on expiry, once
    Confirmed --> GapsComputed : deterministic gap + prereq analysis
    GapsComputed --> MissionPlanUpdated
    ExtractionFailed --> Discarded : parent chooses discard/retake, or upload+1 hour
    ExtractionFailed --> ExtractionQueued : parent retries retained photo before original expiry
    AwaitingRetry --> Extracting
    AwaitingRetry --> Discarded : upload+1 hour
    Confirmed --> PhotoDeleted : retention job
    Discarded --> PhotoDeleted
    PhotoDeleted --> [*]
    MissionPlanUpdated --> [*] : photo bytes deletion scheduled (retention deadline)
```

Invariants (checked by TLC in `specs/ArtifactPipeline.tla`, mirrored by Hypothesis):

- Artifact-derived exercises and gaps require recorded confirmation of the
  photographed source. The independent curriculum path in §1 cannot consume
  a draft or create a school result. M1 uploads only identifier-free, unedited shots;
  M2 can locally crop/mask before uploading only the processed version.
- A parent may confirm supported topics instead of individual work. Save the
  focus and discard the draft together. The next curriculum plan can use the
  focus; no school receipt, mark, exercise or reward comes from the page.
  Letting Knowdom choose clears the focus without changing a saved lesson.
- A received content hash is reserved within the family while its artifact is
  not `Discarded`, including after confirmation or confirmed payload deletion.
  Once discard commits (parent discard or expiry sweep), a new approved
  upload can start a **new capture** at `Uploaded` with the same or different
  bytes, a new identity, and its own upload-time retention deadline. The old
  artifact stays discarded; its jobs cannot write to the new attempt.
  Replaying an upload request returns its original result, without creating
  another artifact. Derived gaps and grants are idempotent. Bounded automatic
  extraction retries reuse the same artifact and do not extend its deadline.
  After terminal failure, a parent may start another bounded run on the same
  retained photo. Only one request can move the failed photo back to queued.
- Delete photo bytes and raw drafts within 24 hours of confirmation or discard.
  Delete rejected duplicates immediately and auto-discard reviews at one hour
  **from upload**. Temporary photos and drafts have the same hard deadline,
  even while extraction is queued, running, or retrying. Reads fail at expiry;
  the sweep deletes the payloads and records one local M1 expiry notice.
  Expiry never extends on worker retry.
  PBT-006 checks that every draft item references the active taxonomy.
- [DEC-031](17-worksheet-practice.md): show incomplete-page warnings, skip
  unusable rows, flag mark conflicts and allow exclusions before confirming
  the remaining legible, mapped rows once. Retake or discard a page with
  no usable work. Confirmation provides a topic/timing receipt; confirmed
  topics inform the next unstarted mission and its parent-visible result.
- Family erasure is terminal for queued/running jobs: a late extraction result
  cannot recreate deleted rows or objects. Identifiers visible on the sheet must
  be absent before upload; otherwise retake or (from M2) crop/mask locally.
- In M2, preview the original locally, then preview and explicitly approve the
  final preprocessed image **after** crop/mask and resizing/contrast. Confirm
  that all relevant problems and marks remain visible; if cropping hides one,
  retake or change the crop before upload. The original never leaves the device.
- `ExtractionFailed` after final retry surfaces to the parent as a retake or
  discard, never as silent loss or a request to type missing problems.

## 3. Economy ledger (F-024) — TLA+-specified

```mermaid
stateDiagram-v2
    [*] --> Proposed : inheritance, mission or confirmed purchase
    Proposed --> Applied : transaction committed
    Applied --> Compensated : overturn remediation (refund entries only)
    Proposed --> Rejected : conflicting key or invalid purchase
    Proposed --> Applied : same request replays without another entry
    Rejected --> [*]
    Applied --> [*]
    Compensated --> [*]
```

Event rules (the statechart is deliberately trivial; the *invariants* carry the weight):

- The [mission policy](decisions/DEC-I270-ember-rewards.md) rewards main
  completion, improvement and optional practice. The ledger enforces the daily cap.
- RewardPolicy versions are bounded: per-event min/max, max adjustment delta, no
  negative amounts; LLM-proposed adjustments must pass the deterministic bounds
  validator before a version exists. The ledger executes versions, never proposals.
- Every entry carries an idempotency key `cause:id`; duplicate application is
  structurally impossible (`Rejected`).
- `balance(kid) >= 0` at all times; `cumulative_spend <= cumulative_earn`. The initial grant is an earn entry counted once.
- Remediation after an overturned dispute only appends compensating entries; history is
  never rewritten (event-sourced). Negative compensation is capped at the current balance.
- Opening the town from home or the result preserves the underlying mission
  state. The town shows the story or the settlement. Site selection opens
  a preview. Cancel returns unchanged. A confirmed affordable purchase at
  the server price updates ownership and balance together. On a lost reply,
  retry the same request. Closing the town restores the original screen.

## 4. Verdict dispute lifecycle (F-014, F-028; F-006 later)

M1 implements feedback capture only ([DEC-027](09-decision-log.md#dec-027--collect-exercise-feedback-without-resolving-reports-in-m1)).
Reporting saves the reason and links the frozen attempt, once per attempt. It does
not change the child's verdict, progress, or rewards. The lifecycle below describes
the deferred resolution design; future model-driven processing needs its own decision.

```mermaid
stateDiagram-v2
    [*] --> Open : Report Verdict pressed (context frozen, reason recorded)
    Open --> ReAdjudicating : immediate, in-process
    ReAdjudicating --> Overturned : frozen acceptance rule accepts answer, recorded verdict rejected
    ReAdjudicating --> MaintainerReview : unresolved or wording/policy defect suspected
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
  acceptance spec, attempt); later edits to the exercise cannot invalidate the
  case. Equivalent value does not imply acceptance when the frozen rule requires
  canonical form (e.g. `2/4` on a simplest-form `1/2` exercise).
- The MVP pipeline executes closure after maintainer review and recording the corpus case.
- Disputes are rate-limited per kid (cap on open cases and temporary cooldown after three dismissed cases) — cheap to file, impossible
  to farm: overturns are decided by math or a maintainer, never by insistence.
- Every overturn increments the verifier escape rate and must produce its corpus entry
  within 48h ([pilot safeguards](verification/pilot.md)).
- Kid-visible remediation: the next session opens with a corrected-verdict notice —
  the app apologizes to the child in words the child reads.

## 5. Insights: reflection proposals and weekly digests (F-031, F-032)

The reflection machine is post-pilot (DEC-003); the first pilot runs the
deterministic planner and digest only.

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
- Weekly digests: every figure (points, mastery deltas, counts) and all first-pilot
  text render deterministically over the stored structured snapshot in both
  locales. LLM prose is deferred; if later enabled, it contains no digits,
  links, or markup and never changes the figures.
