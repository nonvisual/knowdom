# MVP Vertical Milestones (proposal)

Status: proposed for owner review. This is a delivery sequence for the MVP in
[docs/06-mvp-scope.md](06-mvp-scope.md), not a change to its scope or pilot gates.
Approval of this sequence belongs to the project owner; issues can be split from
these outcomes after review. The phase/week estimates in docs/06 are planning
context, not deadlines for these milestones.

## Delivery rule

Each milestone ends with a **runnable, integrated application**: a parent-facing
action produces or changes a kid-facing experience, and the resulting state is
visible and persisted. Demonstrate the stated journey in a browser against
synthetic fixtures, with a working API, database, and frontend. Do not count
isolated services, mocks of the business logic, or a passing unit suite alone as
an exit. Each milestone includes automated integration and E2E proof for its own
journey **and reruns the journeys of earlier milestones**. Keep the application
deployable at each boundary; features not yet delivered are not presented as
working.

**UI recording is a required exit artifact for every milestone.** An independent
UI verification agent drives the milestone's complete parent-to-kid-to-parent
journey against synthetic fixtures at the tested head SHA, checks the visible
result, and records the browser session. Link the recording on the milestone's
PR (or a repository-accessible workflow artifact), with its flow ID or named
journey, head SHA, and outcome; verify that reviewers can open it. Follow the
short, synthetic-only Playwright recording and privacy checks in
[docs/05](05-verification-charter.md#independent-ui-recording). Passing E2E
assertions, screenshots, or a trace alone do not replace the recording. If it
cannot be published, the milestone's exit evidence is incomplete.

These are delivery checkpoints, **not pilot permissions**. Use only synthetic
families and worksheets in application demonstrations until all legal, privacy,
quality, and concurrency gates in docs/05–06 are satisfied. The separate
consented manual-validation track in docs/06 Phase 0.5 uses its approved private
channel and does not imply the application may handle real family data early.
Every exercise a kid can see passes F-021 verification from the first demo; no
raw model text, unverified verdict, or provisional reward path is allowed.

## M1 — A family can complete a safe first mission

**Demo:** A synthetic parent completes onboarding, pairs a synthetic kid's
tablet, and sees the starter grant. The kid signs in with a PIN, starts the
day-one placement mission without uploading schoolwork, answers verified
exercises, gets retry/reveal feedback, can report a verdict, completes the
mission, and returns to a home showing the committed coins and basic progress.
Refresh/re-entry preserves identity, mission, attempts, disputes, and balance.

- **Integrated slice:** F-005 (including install guidance), F-010–F-015,
  F-020/F-021, F-022's placement seed, and F-024/F-025/F-029/F-030
  for the demonstrated placement and default mission; F-028's deterministic
  re-adjudication and maintainer path are present wherever F-014 can report.
  At cold start, when there are no confirmed gaps or FSRS states, F-022
  assembles a bounded mixed A-domain placement block from the active F-025
  taxonomy and F-020's parameterized templates; F-021 derives and verifies
  every answer key before publication. Attempts seed baseline mastery for
  later missions (see
  [mission assembly](03-system-design.md#mission-assembly-f-012-f-022-f-023-f-031)).
  This path does not use a photo or an LLM. Implement the default-policy
  ledger and the shared daily cap, not a UI-only coin counter.
  No real family data in this demo.
- **Exit evidence:** `knowdom check` within its 30-second budget,
  `knowdom verify-exercise --suite all`, `knowdom tlc` for the ledger,
  `knowdom e2e --flow F-005`, `--flow F-014`, and `--flow F-024`, plus
  a separate placement/default-mission browser test against persisted
  synthetic data. The full F-012 golden flow includes extras and exits at M4.
  Exercise-verifier, auth-isolation, idempotent submit/grant, and dispute-corpus
  tests cover the demonstrated paths, including a no-upload cold start and
  mastery seeded from placement attempts. Record the full journey from
  onboarding through placement to home as required above.

## M2 — Parent input changes the next practice

**Demo:** A synthetic parent manually enters a schoolwork result, reviews and
confirms it, sees the topic and next-unstarted-practice receipt, and later opens
the linked result after the kid completes targeted practice. The first mission
still works for a family without schoolwork; an already-started mission does
not change mid-session.

- **Integrated slice:** F-002 manual-entry/correction/confirmation path,
  F-025 taxonomy mapping, F-022/F-023 gap and prerequisite selection for
  confirmed input, and the existing F-012/F-013 runner. Include partial
  credit and parent confirmation as the gate to the kid record. This does
  **not** claim the photo-extraction path of F-001 is done.
- **Exit evidence:** An automated browser flow for manual entry -> receipt ->
  next targeted mission -> parent-visible linked result, plus the M1 flows.
  Integration/property tests prove no unconfirmed result changes mastery or
  rewards, closed-set topics, no mutation of a started mission, bounded
  workloads, and family-scoped receipt/result links. Run `knowdom check`,
  the exercise suite, and applicable E2E/TLC commands. Record the full journey
  from manual entry to the linked result.

## M3 — A photo can enter that same loop safely

**Demo:** On a synthetic worksheet, the parent locally crops/masks and previews
the full page, uploads the redacted version, reviews a complete extracted draft
or corrects/enters an incomplete one, confirms it, and follows the receipt
through the next targeted mission to the linked parent result. Duplicate,
failed-extraction, and discard paths are visible. Manual entry remains usable
when masking or extraction cannot be trusted.

- **Integrated slice:** F-001/F-002/F-026/F-027 and F-009 for the photo path:
  server EXIF stripping; redacted-byte deduplication; strictly validated
  extraction behind a verified EU-region provider port; no external inference
  without verified identifier removal; seven-day absolute byte expiry,
  confirmation/discard purge, export/erasure, and late-worker write
  prevention. Use fake-model fixtures for deterministic E2E; external provider
  use awaits the approved bake-off and provider-route evidence. No real photos
  enter the application at this checkpoint merely because the synthetic demo
  passes.
- **Exit evidence:** Full `knowdom e2e --flow F-001` including incomplete
  draft/manual fallback and linked result, plus earlier flows. Run
  `knowdom check`, exercise suite, and `knowdom tlc` for ArtifactPipeline and
  EconomyLedger. Property/integration tests cover PBT-006/007/012/024,
  retention under stalled jobs, erasure racing extraction, and family
  isolation. Record the full synthetic photo-to-linked-result journey; document
  the actual EU processing route as separate proof. Do not infer privacy
  compliance from fixture-only tests.

## M4 — The loop survives repeated days and failures

**Demo:** The same synthetic family returns on subsequent Berlin-local days.
Rusty and prerequisite topics are selected; the kid completes the default
mission and an optional extra, re-enters an unfinished mission, sees bounded
rewards and a school-day streak, and can recover a locked PIN through the
parent or reset a parent password by email. A reported verdict follows
frozen-rule re-adjudication or reaches a maintainer, not the parent.

- **Integrated slice:** Complete F-008, F-012/F-015, F-022/F-023,
  F-024/F-028/F-030 behavior for multi-day scheduling, recovery, disputes,
  and concurrent/idempotent mission and ledger writes. Preserve the M3
  ingestion/erasure path. Keep F-016/F-017 flagged stubs without spending.
- **Exit evidence:** Browser journeys for second-day practice, extra mission,
  recovery, and both dispute outcomes, plus all previous flows. Run
  `knowdom check`, exercise suite, `knowdom tlc`, and the full
  `knowdom e2e --flow F-012` plus earlier flows.
  Postgres tests (not SQLite substitutes) cover concurrent start/retry,
  atomic shared daily cap, midnight expiry, late submissions, same-day FSRS
  non-advancement, and erasure racing running jobs (PBT-023/024). Exercise
  and dispute corpora remain green. Record a multi-day default-plus-extra
  journey showing the persisted reward and parent-visible result.

## M5 — The parent loop is pilot-ready

**Demo:** Across synthetic weeks, a parent sees a deterministic weekly digest
with separate default/extra completions and distinct practice days, receives
data-backed intervention suggestions and opted-in reminders through the
available push/email channels, and can export or erase the family. The kid's
mission and the full schoolwork-to-result journey continue to work.

- **Integrated slice:** F-007/F-032/F-033 and F-005 install guidance,
  F-009 export/erasure, F-026 retention, and F-029 locale parity. Validate
  all MVP acceptance rows in docs/06; F-016/F-017 remain flagged stubs.
  Do not pull deferred LLM prose, exercise drafting, reflection, spending,
  dashboards, or share cards into the pilot.
- **Exit evidence:** Rerun **all five** golden E2E flows from docs/02 and the
  M2–M4 journeys, `knowdom check`, exercise suite, and `knowdom tlc`.
  Test deterministic digest snapshots in both locales, signal thresholds,
  notification idempotency/preferences/fallback, and full export/erasure.
  Record a synthetic full-loop journey through the parent digest and signals,
  including the kid's targeted practice and linked result.
  Before any real-family pilot, complete the separately reviewed legal
  checklist and pilot evidence gates in docs/06 and docs/05: consent,
  DPIA-lite, independently labeled whole-document evaluation and
  denominators, verified EU inference route, privacy/retention, Postgres
  concurrency, and full-loop evidence. A green synthetic E2E run is not
  evidence of real-document extraction quality or pilot authorization.

## Splitting into issues later

Each milestone is an **outcome**, not one giant implementation issue. Later
issues should be small vertical increments that leave the integrated demo
working, name their F-IDs, and map acceptance criteria to tests/artifacts.
Create prerequisites only when needed to unlock the next demonstrable journey;
do not turn this list into parallel frontend/backend/verification milestones.
Follow [docs/11](11-autonomous-development.md) for issue planning, human
decisions, review, and merge tiers. If review changes MVP scope or trust
contracts, first record the owner's decision in docs/09 and update the
documents of record; this proposal alone does not supersede them.
