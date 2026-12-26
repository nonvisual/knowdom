# How Knowdom chooses tomorrow's maths

**Design proposal for [MVP-1 through MVP-5](06-mvp-scope.md).** The
[product decision](decisions/DEC-I178-school-aligned-tutor.md) is in force.
The [running app](17-worksheet-practice.md) still starts from a worksheet.
The examples below describe the target; [local trials](tutor-feasibility.md)
test parts of it. Approval of the architecture is pending.

## One ordinary week

On Monday the parent sets a routine. There is no worksheet. The tablet offers
one short session drawn from reviewed Brandenburg Grade 4 material. The parent
sees “based on grade expectations”; we don't know what the class is studying.
Tuesday's choices use Monday's attempts. Two weeks without uploads work the
same way. A parent can change focus without taking over lesson planning.

Suppose a marked page later shows a mistake on `96 ÷ 8`. Try `84 ÷ 7` and
`7 × □ = 84`. Getting the second right after seeing the first solution is
useful practice but weak evidence. Try a different fact family later, alone.
If multiplication is strong but division still fails, teach the connection.
If both fail, check multiplication facts. A correct quotient says nothing
about the written method unless the child also demonstrated the steps.

## The smallest system that supports this

Keep the FastAPI application, PostgreSQL, existing job queue and React client
(ADR-001/003). Separate responsibilities inside the application:

1. **Record evidence.** Confirmed school observations and graded attempts
   update a per-skill view. Parent focus and test dates express intent.
2. **Choose learning goals.** The teacher proposes what to teach, why and
   what result would change its mind. The deterministic scheduler validates
   and fills a time-bounded plan.
3. **Prepare choices in advance.** A worker generates and checks candidates.
   The session selects only published items. Neither Start nor Help waits
   for a model.
4. **Teach and observe.** The runner records independent work, assistance
   and outcomes. Parent advice and the next plan read the same evidence.

Use the existing family boundary throughout. Keep reusable verified content
free of family data; keep personal selections, evidence and plans private.
Key preparation by evidence revision, focus, calendar day, curriculum and
content versions. Discard stale results before activation; duplicate jobs
must not create another session, attempt or grant. Freeze started work.

## Learner model · MVP-1, MVP-3

| Record | What it means | What it cannot establish |
| --- | --- | --- |
| School observation | Confirmed task structure, method if visible, observed response and mark, source and date if known | Whether the child worked alone; an unreadable response is unknown |
| Practice attempt | Frozen item, skill, method, representation, difficulty, first answer, subsequent help, retries and verdict | A retry is not a second independent success |
| Skill view | Recent independent successes and difficulties, assisted work, last unfamiliar check, evidence references and next review | No evidence means unchecked, not weak |
| Teaching hypothesis | Tentative explanation, supporting evidence, counterexample to try and expiry | Never a diagnosis, grade or new observed fact |

Use the [curriculum](07-curriculum-taxonomy.md) for skill identity and
prerequisites. Keep skill separate from screen layout. Rebuild the view from
retained evidence after correction or dispute; exclude contested evidence
while unresolved. Preserve disagreement: strong app results and a weak school
result prompt a school-like check rather than averaging the two away.

### ADR-004 — Scheduling: FSRS on topic mastery

Use due dates as one input to selection. Require delayed independent success
in a different example before describing learning as secure. Track what was
actually sampled; a changed colour or reordered operands is not transfer.

### Practice reflection (F-031)

Give the AI teacher a bounded summary, eligible skills and available time.
Ask for ranked goals with evidence IDs, a strategy, an alternative if stuck
and a later check. Reject unknown references, unsupported methods and excess
work. The core owns state. On timeout or invalid advice, prioritize explicit
focus, recent difficulties, due reviews and unsampled grade material within
the same bounds. New learners start with approachable probes, not a long exam.

### Mission assembly (F-012, F-022, F-023, F-031)

Select an accessible opening, focused work and an independent check where
time permits. Reserve alternatives for help. Repeated difficulty switches
representation or steps back to a prerequisite; independent success moves
on. Replace remaining slots rather than extending the session. Avoid exact
and structural repeats unless deliberately revisiting a skill.

**Test mode (MVP-4)** overlays this plan. A date and editable topic list
or confirmed revision sheet create a coverage list. Work backwards from
available sessions, reserving room for unfamiliar mixed work without hints.
A missed day or a test tomorrow means fewer priorities, not doubled time.
Show demonstrated, still difficult and unchecked topics separately. End
the overlay at the test, retain learning evidence and accept corrected work.

## Schoolwork as optional evidence · MVP-3

### Ingestion (F-001, F-002, F-026)

Read the page as regions: instructions, related tasks, working, answers and
teacher marks. Keep their associations. Distinguish what was printed, what
was written and what was inferred. Treat page text as data, never instructions
to the model. Check row coverage and answer bindings independently. A reader
claiming “complete” does not mean every task can become practice.

Show a compact preview with clear rows grouped for one confirmation. Highlight
uncertainties and exclusions; let the parent omit rows or retake the page.
Keep a clear task with an unknown answer as context only. A conflicting mark
is not an automatic mistake. Persist only confirmed structured observations;
discard raw drafts and photos. If nothing is usable, explain why and keep
today's session available. Accept varied pages; promise similar practice
only where the method can be represented and checked.

## Exercise engine and verification · MVP-2, MVP-3

### Exercise generation (F-020, F-021) — the trust pipeline

Propose a small typed language: quantities and units, relations, unknowns,
ordered steps, allowed answers and presentation choices. For example,
`product(7,12,84)` can hide the product or a factor or ask for the inverse
division. A written method adds checkable intermediate relations. Compose
existing parts freely; new mathematical semantics need a solver, grading
rules and display tests before publication. No generated code or HTML.
Allow both model proposals and deterministic construction in trials. The
[explicit-prompt trial](tutor-feasibility.md#retry-with-explicit-instructions-and-a-worked-example)
supports transforming known facts; independent generation remains unproven.

1. Validate the schema, curriculum bounds, requested skill, method and
   difficulty. Reject undefined operations and missing information.
2. Hide any proposed key. Solve the visible constraints with SymPy and exact
   arithmetic. Require a unique solution for single-answer items or a proved
   acceptance rule for alternatives. Check each hint and solution transition.
3. Derive the child view and help from checked relations and localized text.
   Check notation, units, blank positions, readability and that the displayed
   question still means the same thing. Test the actual rendering separately.
4. For novel model compositions, have a separate reviewer interpret the
   visible task without the key or author rationale. Reject disagreement,
   ambiguity or unavailable required review. Agreement cannot override a
   failed proof. Unverifiable prose stays out of child content.
5. Freeze the verified task, help, answer rule, versions and check results.
   Retry within budget, then use verified alternatives. Maintain a checked
   grade-level reserve independent of uploads and model availability. If a
   requested method has no safe item, mark coverage missing and use another
   goal. Never count the substitute as that method.

### Grading & verdict (F-013, F-014)

The server grades against the frozen rule, with exact fractions and SymPy.
Keep answer keys server-side until reveal. Distinguish invalid input from a
wrong answer. A repeated submission returns the original result.

### Dispute pipeline (F-014 report button, F-028, F-006 later)

Let the child flag and continue. Independently recheck the frozen task and
submission. Escalate unresolved cases to maintainers, never parents. Add a
regression or stability case before closure. Reports do not earn rewards.

## Child and parent experience

### Frontend architecture

**MVP-2:** One “Start today” or “Continue” action, estimated duration, one
clear task at a time. Offer a specific hint, retry, worked example and a
way forward. During an independent test check, let the child pass and see
help afterwards. Save progress across interruption and midnight. Finish
with a concrete accomplishment and a clear stopping point. Keep additional
practice optional. Update the [statecharts](04-statecharts.md) before changing
the XState runner.

### Parent signals and weekly digest (F-007, F-032)

**MVP-5:** Show one evidenced strength, one difficulty, next practice and
whether help is needed. Example: “Multiplication is going well in practice.
We'll check division again on Friday. No action needed.” Show school evidence
separately. When evidence is sparse, say so. Recommend duration and frequency
as a starting routine; adjust only with evidence such as repeated unfinished
sessions or delayed recall. If different approaches fail, show examples and
one action, such as asking the teacher which written method the class uses.
Compute facts deterministically; the optional parent digest may only phrase
validated facts under the [existing rules](../AGENTS.md).

### Notifications (F-033)

Respect parent timing and opt-outs. Missing worksheets are not a reason to
intervene. Judge value using [family outcomes](06-mvp-scope.md#how-the-family-can-judge-value).

## Engineering constraints retained

### ADR-002 — LLM boundary: one module, provider port, EU inference

All model calls stay in `backend/app/services/llm/`, behind strict bounded
Pydantic schemas. No model writes state, grades or grants. Require verified
EU processing routes, consent and the [pilot gates](verification/pilot.md)
before family use. A model name or retention promise is not residency proof.
Keep synthetic benchmarks separate. Bound attempts and measure latency,
tokens and cost per usable result including failures (ADR-008).

### ADR-006 — i18n: keyed from day one, `de` default, `en` complete

Use keyed UI and checked locale parity. Keep German school notation, units
and decimal comma stable across UI locales.

### ADR-007 — Auth: parent JWT, kid PIN

Keep parent authentication, paired child sessions, scoped tokens, PIN
lockout and family isolation. Rate-limit auth and uploads. No child PII,
raw prompts or page content in logs, analytics or third-party trackers.

### ADR-009 — Flexible, bounded reward policy (replaces the effort-only economy)

Keep versioned, bounded grants, daily caps, idempotent ledger and default
policy. Caps never block practice. No spending or model tuning in this design.
Retain the [formal checks](../specs/README.md) (ADR-005); existing proofs do
not cover proposed transitions.

### Hosted pilot (F-001/F-026)

Retain [DEC-024](09-decision-log.md#dec-024--keep-pilot-worksheets-outside-ovhcloud-system-backups):
OVHcloud Germany, separate private Scaleway Paris temporary and recovery
storage. Strip metadata, exclude identifiable work before upload, stream
temporary payloads outside backed-up disks, logs and jobs. Delete on
confirmation or within one hour; enforce expiry even if cleanup lags. Test
rollback, late writes, erasure and restore against encrypted filtered backups.
This proposal grants no deployment or pilot permission.
