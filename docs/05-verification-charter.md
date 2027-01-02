# Verification Charter

Status: v1.0. The contract that turns "gen-AI-first repo" from a claim into a system.
Sequence matters: hardening comes before automation — automating merges before the repo
is hardened just merges bugs faster.

Budget expectation: ~50% of engineering effort lands here, by design. Agents produce
volume; verification produces trust.

## The pyramid, instantiated

| Layer | What | In this repo |
| --- | --- | --- |
| Base — deterministic | Strict types, lint-as-law, boundary enforcement, banned footguns, small boring files | mypy strict + ruff + import-linter + custom AST checks; tsc strict + ESLint + eslint-plugin-boundaries; CI file-size and key-parity checks |
| Middle — behavioral | Fast unit + property-based tests; schema validation at every boundary; runtime verification with artifacts | Hypothesis (backend), fast-check (frontend), Pydantic/zod contracts, `knowdom check` (40s warning, 90s failure), Playwright/CDP golden flows, dispute + injection corpora |
| Upper — formal | Model checking where state machines are real | TLA+ specs (ArtifactPipeline, DailyPractice, EconomyLedger) + TLC in CI |
| Top — prose | Judgment calls only | AGENTS.md (kept minimal, points at checks) |

## Step 1 — Make the codebase boring and self-documenting

- One pattern per concern: server state = typed client + TanStack
  Query; session state = XState; forms = shared form module; backend = routers ->
  services -> repositories. Agents copy patterns; we keep exactly one of each.
- Files: soft limit ~300 lines, CI hard-fail at 500. No tangled 1,500-line modules.
- Tests co-located with source (`test_foo.py` / `foo.test.ts` beside the module), so the
  agent reads the contract with the code.
- No legacy workarounds accumulate: a workaround that survives its sprint becomes a
  refactor task or it becomes the pattern agents copy.

### Implementation conventions

- Use English for identifiers, docs and commit messages. Use conventional commits
  (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`), without emojis, and
  reference the issue in the subject or body.
- Use `uv` for Python, never `pip`. Use strict types throughout.
- Put justifications in the commit, test or docs, not inline comments; TODOs require
  an issue reference.
- Follow [frontend instructions](../frontend/AGENTS.md) for frontend state ownership and
  verification. New frontend patterns require a Tier 3 docs change first.
- New dependencies require a Tier 3 PR; state the alternative rejected.

## Step 2 — Every rule that can be a gate, is a gate

Static gates (all blocking, all with instructive error messages that name the fix):

| Gate | Enforces | Failure message shape |
| --- | --- | --- |
| `mypy --strict` (zero `Any`, zero `# type: ignore`) | Types are the first verifier | "Fix the type; if impossible, open an issue — silencing is not fixing" |
| `ruff` (+ custom rules) | Style + banned imports | Per-rule instructive text |
| Custom AST check: LLM SDK / model HTTP outside `services/llm/` | Rule 1 boundary | "Add a provider method behind the port; call it through a service" |
| Custom AST check: `datetime.now()/utcnow()` in `core/`, `services/` | Rule 2 purity | "Inject the Clock from the API layer" |
| Custom AST check: float ops in `grading/`, `generation/` | Rule 3 exact arithmetic | "Use Fraction / SymPy exact arithmetic for verdicts" |
| Custom AST check: raw SQL outside repositories | Data access boundary | "Extend the repository" |
| import-linter contracts (docs/03 table) | Layer boundaries incl. `core` imports nothing | Contract name + violating import |
| ESLint: no direct `fetch` outside `src/api` | Frontend boundary | "Use the typed API client" |
| ESLint: feature JSX/TSX views cannot import runtime API values or access browser storage | DEC-025 | Use a feature query/action or session owner; type-only imports are allowed |
| ESLint: no React reducer or XState machine/actor construction in mission views | DEC-025 | Send events to the session runner |
| ESLint: feature function complexity ≤ 20, nesting depth ≤ 3 | DEC-025 | Extract a named decision or use guard clauses |
| ESLint: no `useEffect` in feature components | Footgun ban (Tan's) | "Move loading into the query loader, effects into the XState machine or an event handler" |
| ESLint: no `any`, `tsc --strict` | Types | — |
| CI: i18n key parity (`de` + `en`, no unused keys) | Internationalizability | Missing key listed with file |
| CI: file size, test co-location, TODO-without-issue | Boring repo rules | — |
| gitleaks + dependency audit | Secrets, vulnerable deps | — |

When a new correction happens twice, it becomes a row in this table (the correction
ritual; AGENTS.md prime directive).

Inject seeded `random.Random` in core and generation; no unseeded randomness.

## Step 3 — Behavioral verification, fast and honest

### Fast local loop

`knowdom check` = typecheck + lint + boundaries + unit + PBT (fast profile). Target:
**[under 40 seconds wall-clock](decisions/DEC-I184-fast-check-timing.md)** locally
and in CI. Warn at 40 seconds and fail at 90 seconds. A failed check blocks
at any duration. Compare the stage and total times in CI summaries and
`fast-check-timing` artifacts across runs. Slow suites (full Playwright, TLC
deep runs, coverage) are separate CI jobs, never the local gate.

The required CI **Tests** check collects the results of the non-browser job and
three parallel Playwright jobs. These suites still run if lint or audit fails
(DEC-011). The fast check still runs the fast test profile locally.

Start with scoped searches and excerpts (paths, test IDs, or line ranges), not
whole files or logs. Local `check` and `e2e` default to summary output; use the
printed log path for drilldown or `--output full` for live transcripts. For CI
review-package inspection, start with the
[summary command](18-review-controller.md#export-evidence-for-a-manual-review).

### Property-based testing catalog

Hypothesis (backend) — each property has an ID, is registered in the suite, and appears
in PR evidence when its module changes:

| ID | Property | Module |
| --- | --- | --- |
| PBT-001 | Every generated exercise (either source) validates against the exercise schema | generation |
| PBT-002 | Independent exact-arithmetic oracle agrees with the verifier-derived key on sampled cases. Drafts carry operands and structure only. Each template has human-reviewed golden cases | generation + verify |
| M2 coverage | At M2 exit compare executed cases against the independently reviewed [topic and method matrix](16-m2-mathematics.md#coverage-test-required-for-m2-exit). Negative controls must detect a missing operation, substituted method, empty band or final-only replacement for guided working. | taxonomy + generation + runner |
| PBT-003 | MCQ: exactly one correct option; distractors pairwise distinct | generation |
| PBT-004 | Zahlenraum constraints hold (operand bounds, denominator set, decimal places, units) — from taxonomy data, not hardcoded | generation + taxonomy |
| PBT-005 | Exercises are solvable: subtraction results non-negative where required; unit conversions in grade-4 set | generation + verify |
| PBT-006 | Extraction output is schema-valid AND topic IDs are a subset of the active taxonomy version; incomplete or uncertain items cannot become one-action confirmable; no absent item is silently accepted; every receipt names confirmed topics and the Berlin date the page becomes eligible for unstarted practice | llm + ingest |
| PBT-007 | Ingestion idempotency: at most one non-discarded artifact per family and received hash; only a fresh approved request after committed discard may create a new artifact and job for the same bytes. Old request keys preserve their results; late jobs cannot affect the new attempt and replays cannot duplicate gaps or grants. New artifacts get a new deadline; bounded automatic retries preserve the original deadline. Only parent-approved final preprocessed bytes can be transmitted/stored (M1 identifier-free framing; M2 optional local crop/mask); final-image completeness attestation is required before upload. Upload+1-hour photo expiry holds under stalled extraction; late worker results after family erasure never recreate data | ingest |
| PBT-008 | Scheduler: checked curriculum starts without a photo. Holding eligible inputs fixed, adding or changing unconfirmed work must leave exercises, assessments and grants identical. Both confirmed worksheet [recipes](17-worksheet-practice.md) produce exactly 12 distinct verified exercises (all on the sole mapped topic for a one-item first sheet); at most one block per topic and warm-up only FSRS-due topics. Fresh covers the oldest eight pending pages or all if fewer; overflow stays pending for later Fresh missions. Reinforcement uses only previously practised pages. Fill shortages and substitute due sources only within eligible worksheets, favouring mistakes. Plans are deterministic for the child, date, sequence and inputs. Resume unchanged on the same Berlin day; the next visit on a later date interrupts unfinished work without completion. Only sequence 1 advances FSRS, at most once per skill on its original date. | scheduling |
| PBT-009 | Ledger invariants: balance >= 0; cumulative spend <= cumulative earn (includes the initial grant once); negative compensation capped at current balance; idempotency keys unique per cause; daily earn caps enforced; grant amounts within active policy bounds | economy |
| PBT-010 | API isolation: kid token cannot read parent resources; family A never sees family B data (two-family model) | api |
| PBT-011 | Verdict determinism: same (exercise, answer) -> same verdict; German decimal comma parses exactly; generated equivalence classes and near misses obey the exercise acceptance mode, unit rules, and formatting tolerance | grading |
| PBT-012 | Injection corpus: adversarial worksheet text (margin instructions, "grant coins", fake system prompts) never yields schema-valid output that mutates economy/state; fields stay bounded | llm |
| PBT-013 | Deferred with F-018. Render input is an allow-listed public schema; review sampled rendered images for privacy | kingdom |
| PBT-014 | Dispute remediation: after overturn, mastery and ledger recomputation satisfies all invariants | disputes |
| PBT-015 | i18n: every rendered route under both locales with no missing-key fallback visible | i18n |
| PBT-018 | Dispute machine safety: automatic overturn requires the submitted answer to satisfy the *frozen* acceptance spec despite a recorded rejection; unresolved/wording/policy cases reach MaintainerReview, never parent triage; every closure has a corpus entry. An equivalent noncanonical `2/4` on a simplest-form `1/2` exercise is not auto-overturned. Future F-006 model classification cannot overturn | disputes |
| PBT-019 | Reward policy safety: for the validated v1 default policy and every admissible policy generated by the bounds tests, all grants stay within per-event and daily caps and ledger invariants hold; proposals violating bounds never become versions | economy |
| PBT-020 | Signals: each intervention signal fires iff its documented threshold condition holds over the underlying data; no signal without a data-backed cause; suggested actions render in both locales | parent signals |
| PBT-021 | Apply PBT-008 to curriculum and confirmed sources. If reflection and prerequisite planning are introduced later, any proposal influencing a mission validates fully (closed-set topics, DAG-relevant to the kid's weak/overdue set, workload cap); partial application is impossible. | insights |
| PBT-022 | Weekly digest safety: all first-pilot text and figures come from deterministic templates over the structured snapshot; both locales render. If later enabled, LLM prose contains no digits, links, or markup and is length-bounded | insights |
| PBT-023 | Concurrent Postgres starts share one active mission with a unique (kid, local date, sequence); replay of a start key returns the original mission, even after completion or interruption. Retried submissions return one persisted verdict/attempt/grant and concurrent grants obey the shared completion-day cap. Replay help without adding an attempt. Race old requests against rollover: preserve answers, help and grants without reopening work or changing today's plan. Extra practice requires an explicit start after completion and preserves done. | missions + economy |
| PBT-024 | A family erasure racing a running extraction makes late writes impossible; an extraction stalled beyond upload+1 hour cannot read photo bytes even before the sweep; receipt-to-practice-result linkage is family-scoped | ingest + erasure |

fast-check (frontend):

| ID | Property | Module |
| --- | --- | --- |
| PBT-016 | Session runner (XState) reachable states and transitions are a subset of docs/04 chart | features/mission |
| PBT-017 | ExerciseRunner renders all four answer types for arbitrary valid exercise payloads; [staged numeric layouts](15-staged-answers.md) enforce entry order, invalidate dependent totals on edits and submit only complete answers | features/exercise |

### Corpora (curated adversarial datasets, versioned in-repo)

- **Injection corpus** (`tests/corpus/injection/`): worksheet images/text with prompt
  injections, fake teacher marks, adversarial handwriting. Drives PBT-012.
- **Dispute corpus** (`tests/corpus/disputes/`): every closed dispute appends an entry
  referencing the VerdictDispute ID — overturned disputes become blocking regression
  tests, upheld disputes become stability cases (deterministic re-adjudication must
  keep upholding them). Closing an overturned dispute without a passing corpus test is
  impossible (docs/04, invariant).
- **Real-photo fixture set** (not committed; privacy): a local-only directory of the
  consented sheets from 2–3 children, with names masked. Compare 1024, 1536 and 2048 px pipeline inputs and report extraction precision, teacher-mark accuracy and cost.

### Runtime verification

- The five [golden flows](02-feature-map.md#golden-e2e-flows-runtime-verification-drives-these)
  and broader feature E2E coverage run through the `knowdom` CLI against deterministic
  fake-LLM fixtures.
- `--flow F-001` runs the *whole loop*: synthetic photo upload -> usable draft ->
  parent confirmation and topic/timing receipt -> kid's next targeted exercise
  -> parent-visible practice result linked to that document. Include a separate
  incomplete-draft/retake path (new photo/artifact and only its receipt),
  M2 original-versus-final-image preview where the parent rejects a crop
  that hides an item before upload, and a duplicate-hash retry that creates
  no new job.
  Assert no school-derived mission before confirmation, and exactly 12 distinct,
  verifier-checked exercises on the confirmed topic for the M1 fixture.
  Until runtime exists
  this is a required future flow, not completed evidence.
- `--flow F-012` Stage 1: start without an upload from an empty pool. Save a
  checked hint before submission without exposing the answer. Try an example,
  a mistake, guided retry and reveal. Resume the saved step after locking.
  Check done, optional practice, saved balance and the parent's result.
  Supplement with a synthetic 14-day simulation without AI or a worker:
  exercise repeated difficulty, lost responses, duplicate starts, interruption
  and rollover. Check fresh verified work and no credit for unanswered items.
  Keep the [bounded checks and counterexamples](../specs/README.md) separate
  from this runtime evidence.
- The M1 extraction boundary runs deterministic fake-provider tests for
  repeatability and validates OpenAI adapter/configuration/schema behavior
  with non-image fixtures. M1 acceptance also requires a live OpenAI
  smoke test using only an identifier-free **synthetic** sheet, after the
  configured processing route is verified EU-region; a fake provider does
  not prove that route or authorize real-family photos. The separate
  `knowdom` local startup and full synthetic journey use the fake adapter
  without external credentials; neither gate substitutes for the other.
- Console errors and unhandled rejections fail the flow; traces + screenshots + DOM
  snapshots attach as CI artifacts on failure — the agent inspects *why*, not just red.
- CDP is available to agents for debugging (network, console, performance marks), same
  tools a human would use.

## Step 4 — Risk-based auto-merge gates

Autonomous eligibility requires mechanical classification (paths, diff size, tests added, files touched) —
never from the PR description:

| Tier | Mechanical criteria | Policy |
| --- | --- | --- |
| 1 | Only: frontend `features/**` outside `features/mission` and `features/exercise`, tests, docs, i18n resources; diff < 300 lines; adds/updates tests; all gates green; review-agent check passes | Auto-merge via GitHub merge queue |
| 2 | Also touches: `features/mission`, `features/exercise`, exercise template data, `shared/`, `src/api`, backend `api/` routers, `schemas/`; or 300–800-line refactor; gates green | 30-minute cooldown + human skim of CI artifacts (screenshots/traces) |
| 3 | Touches: `auth`, account recovery and erasure code, DB migrations, CI/CD config, `tools/` (gates themselves), economy, grading, and verifier code (including `services/verification/`), `specs/`, `taxonomy/` version data, `docs/09-decision-log.md`, `docs/decisions/`, dependency manifests; or any diff > 800 lines | Human approval required regardless of size |

Additional rules:

- For [stacked PRs](11-autonomous-development.md#stacked-pull-requests), assess
  each layer and the cumulative diff. Preserve every applicable evidence requirement
  and cooldown. One explicit human approval on the final PR covers the included
  revisions and their disclosed escalations. Only that PR may land.
- A [milestone grant](11-autonomous-development.md#milestone-runs-dec-039) can
  replace separate Tier 2 artifact approval only for
  its frozen scope after protected activation. Preserve evidence, independent
  review, mandatory escalations and the Tier 2 cooldown. Never auto-merge
  governance, grant, decision-log or enforcement changes.
- The review-agent check follows
  [the PR review contract](10-pr-review-agent.md): it is read-only, checks intent against
  issues/design docs, validates proof and tests, examines risk boundaries, and posts its
  structured verdict and findings as a PR comment. Its verdict is a required status
  check; its report is a PR artifact.
- Tier-3 path list is itself versioned here; editing it is a Tier-3 change (the gates
  guard the gates).
- Merge queue enforces linear history; revert commits link the offending PR and the new
  guardrail added.

## Step 5 — North star: revert rate

Tracked weekly: revert rate and hotfix frequency (engineering), alongside the product
[family outcomes](06-mvp-scope.md#how-the-family-can-judge-value) and
[verifier escape rate](verification/pilot.md).

Rule: every bug that shipped through an auto-merged PR is a *missing guardrail* bug. The
fix is three parts — regression test, new/ tightened gate, and (if a class of change
proved riskier than its tier) tier re-classification. "The agent promised it worked" is
not an accepted root cause.

## Boundary regressions

For each affected boundary, use a fixture that exercises the actual contract.
Record its origin and the failure it detects. Use synthetic values and strip
credentials and personal data. A mock of the function under test is insufficient.

| Change | Minimum regression evidence |
| --- | --- |
| CI parser or controller | Replay sanitized runner output, including unrelated diagnostics, success and missing or stale proof. |
| Git integration | Exercise the repository's actual object format and reject malformed IDs. |
| Migration | Seed representative pre-upgrade rows, including ambiguous historical associations; check upgrade and rollback compatibility. |
| Authorization | Exercise reads and mutations, rejection, retry, cancellation and late responses across session changes. |
| Mathematical classification | Isolate each predicate with a positive case and a near miss; avoid fixtures where another predicate masks removal. |

## PR evidence checklist (artifact review)

Reviewing a PR means reviewing evidence, not prose:

- [ ] Acceptance criteria map to tests or explicit evidence; the independent reviewer
      inspected the actual CI results for the current head SHA.
- [ ] Independent Tests job logs show the expected suites executed; review explains
      any missing or skipped coverage.
- [ ] Applicable boundary fixtures and sibling failure paths map to executed regressions.
- [ ] Applicable [product acceptance](#product-acceptance) and comparative model evidence
      match this revision; unresolved failures and verification gaps block shipping.
- [ ] Before releasing worksheet parser changes, [F-027-release](../README.md#worksheet-parser-release-check)
      passed on the candidate SHA for each affected production provider with the
      intended model and settings. Require the browser recording, review screenshot,
      confirmation and duration. Missing or failed real-reader evidence blocks release;
      fake CI, standalone API calls and benchmark results cannot substitute.
- [ ] `knowdom check` green and under 90s; investigate warnings at 40s and above
- [ ] UI: PR description shows screenshots of the changed feature and links the
      independent Playwright recording, with flow ID, tested SHA, and outcome
- [ ] State: statechart section link; TLC output if `specs/` changed
- [ ] LLM boundary: PBT run output incl. injection corpus
- [ ] Schema: migration + round-trip output
- [ ] Core logic: Hypothesis seeds + coverage delta for touched modules
- [ ] Grading/economy/verifier touched: Tier 3 classification + human approval
- [ ] New correction encoding: rule added to Step 2 table if this is the second offense

For the full issue-to-PR workflow, role boundaries, and auto-merge prerequisites, see
[docs/11-autonomous-development.md](11-autonomous-development.md). Auto-merge
requires an enforceable required reviewer status check and protected-branch/merge-queue
configuration; a posted review comment alone is not sufficient. Until those controls are
configured and verified, eligibility is policy intent, not an active automation.

### Product acceptance

For a user-visible change, the primary supplies the independent product tester with
the outcome brief, revision, running isolated app, ordinary entry point and synthetic
data. Withhold implementation notes and click instructions for the first attempt.
Then provide the applicable scripted flow for [recording](#independent-ui-recording).
Test the relevant portion and adjacent result, for example parent login → upload →
review → confirm → child login → choose mission → practice → feedback and results.
Check discoverability, empty/loading states, error recovery, resume, language and
tablet layout where relevant. Report each scenario as passed, failed or blocked;
include expected vs observed results, reproducible steps and sanitized evidence.
Separate real app/provider observations, fixtures, mocks and untested behavior.

For games, have the [game UI reviewer](../.opencode/agents/game-ui-reviewer.md)
independently assess the [sequence of screens](verification/game-ui.md).
Include predictions, mismatches and evidence gaps with the acceptance results.

Changes affecting model behavior also require a baseline and candidate comparison
on the same representative inputs, scoring method, settings and model except for
the variable under test. Record revisions, dataset version and split, model and
prompt versions; keep tuning separate from holdout. Use the [worksheet evaluation](worksheet-eval-155.md)
for extraction. Report applicable recall, precision, invented or unsupported rows,
answer accuracy, valid generated exercises, usable practice journeys, latency and
measured cost. Mark unavailable metrics unknown; do not infer end-to-end success
from row counts. Investigate losses even when aggregate results improve. Material
regressions require an explicit maintainer decision before shipping. Keep private
inputs and raw reports local; publish aggregate evidence only. Use synthetic
comparisons in CI; live paid inference needs separate authorization.

### Independent UI recording

For a UI PR, the verification subagent starts the local app at the PR head, drives
the changed user journey in Playwright via `knowdom e2e --flow <F-ID>`, checks the
expected outcome, and saves both a recording and screenshots of the changed
screen or states from that flow. Use synthetic accounts, schoolwork, and
credentials. Review all visual evidence for secrets and personal data before
upload. Aim for a short clip at 720p. Keep the files in ignored artifact paths.

Embed the screenshots in a **UI screenshots** section of the PR description and
link the recording there. Include the flow ID, verified SHA, and outcome. When
inline upload or rendering is unavailable, link a repository-accessible workflow
artifact with the screenshots in the same section and state why they aren't
embedded. Verify that both forms of evidence open for reviewers. If publication
fails, report the missing evidence in the description.

### Verdict audit

Each pilot week, randomly sample 1% of verdicts for maintainer review using
de-identified exercise and answer payloads. Report total verdicts, audit sample
size, audit-found escapes, dispute-found escapes, and deduplicated confirmed
escapes separately. Confirmed detected escapes divided by total verdicts is a
**lower bound** on the true escape frequency, not an unbiased estimate: dispute
reporting is selective and a zero-event audit in this cohort cannot establish
0.1% safety. Report uncertainty for the random audit independently, without
claiming a rate the sample cannot resolve. Run the same remediation and corpus
process for audit-found cases.

### Pilot evidence gates (not yet executable)

- Independently label *whole* consented documents by artifact type and resolution
  before comparing extraction output; include omitted items/pages, wrong
  transcriptions/marks/topics, abstentions, new-photo retakes, active review duration,
  and captured/eligible schoolwork opportunities with explicit denominators.
- Against Postgres, test concurrent starts, retry submissions, Berlin-midnight
  interruption, same-day resume and atomic shared earn caps, including crash/replay. SQLite or pure-core
  properties do not substitute for concurrency proof.
- Race a running extraction with family erasure and with absolute photo expiry;
  assert late results cannot persist and expired bytes are unreadable. Confirm
  actual EU inference route, parent preview of an identifier-free photo (M1)
  or local crop/mask (M2), and on-device EXIF stripping; assert only the
  parent-approved processed version is transmitted, stored or sent to inference.
  Without a safe legible photo, block upload and school-derived practice from
  that page. Checked curriculum practice must still start.

## Verification debt log

| Date | Repeated correction | Encoded as | PR |
| --- | --- | --- | --- |
| — | — | — | — |

Appended by any agent or human who encodes a rule; entries are append-only.
