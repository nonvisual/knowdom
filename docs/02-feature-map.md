# Feature Map

Status: v1.0. Every user-facing feature has a stable ID. This map is the shared
vocabulary for agents, tests, routes, commits, and runtime verification — the same idea
as a site map of user flows: nobody says "the thingy in the left sidebar", everybody says
F-013 ExerciseRunner.

Rules:

- IDs are stable and never reused. Features get removed by marking them `Removed`, not
  by deleting rows.
- Adding or changing a feature is a PR against this file *first*; code follows the map,
  never the reverse.
- Frontend feature folders are named `src/features/<kebab-name>/`, E2E golden flows are
  named `--flow <F-ID>`, commits reference the ID (`feat(F-013): ...`).

Status: **MVP** = in v1 scope; **Stub** = present in v1 as a flagged placeholder with no
behavior; **Later** = designed for, out of v1; **Removed** = parked.

## Parent-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-001 | PhotoIngest | MVP | Upload a photo of a test/homework/class-work page; EXIF stripped; dedupe by hash; job enqueued. |
| F-002 | ExtractionReview | MVP | Parent reviews the extracted items (problem text, kid answer, correct/incorrect, proposed topic tags) and confirms or corrects. Confirmation is the gate into the kid's record. |
| F-003 | WeakTopicsDashboard | MVP | Current weak and rusty topics per kid, with mastery trend and prerequisite diagnosis ("missing basics"). |
| F-004 | ProgressTimeline | MVP | Mastery history per topic over weeks; mission completion history. |
| F-005 | ConsentGate | MVP | Onboarding: parent account, kid profile, consent record, PIN setup, initial kingdom grant. |
| F-006 | DisputeTriage | MVP | Automatic dispute resolution: deterministic re-adjudication (exact symbolic equivalence) resolves most cases instantly; the rest flow to an LLM-assisted maintainer queue (LLM classifies close-vs-escalate; only a human maintainer overturns). Parents have no triage duties. |
| F-007 | InterventionSignals | MVP | Proactive parent alerts with concrete suggested actions when something is off: broken ingestion streak, mission completion dropping, a topic not improving despite practice (prerequisite gap?), retry/frustration spikes, rising dispute rate. Deterministic, versioned thresholds; in-app alerts feeding the F-032 weekly digest. |
| F-032 | WeeklyDigest | MVP | LLM-written weekly progress summary from structured data: mastery deltas, missions completed, points earned, weak topics, intervention signals, recommendations. Figures come from deterministic templates; the LLM writes only connective prose, in the parent's locale; the structured snapshot is stored as the audit trail. |
| F-044 | ParentWeeklyReport | Later | Email/print delivery channel for the F-032 weekly digest. |

## Kid-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-010 | KidLogin | MVP | Avatar + 4-digit PIN on a shared tablet; rate-limited with lockout; German UI. |
| F-011 | KingdomHome | MVP | The kid's kingdom scene with today's mission call-to-action and streak status. |
| F-012 | DailyMission | MVP | One bounded mission per day (~10 min, <= 12 exercises): warm-up on rusty topics + practice on current gaps; difficulty ramps; ends with a summary. |
| F-013 | ExerciseRunner | MVP | Renders one exercise with structured answer input: multiple choice, numeric, fraction keypad, value+unit. Records attempts and latency. |
| F-014 | VerdictFeedback | MVP | Correct/incorrect verdict with one guided retry, then a step-by-step reveal; **Report Verdict button** files a dispute (reason picker, rate-limited) with full context attached. |
| F-015 | RewardMoment | MVP | Coin animation on mission completion and streak milestones; deterministic grant rules from the default RewardPolicy (adaptive tuning deferred — ADR-009 scope note). |
| F-016 | DecorationShop | Stub | Placeholder UI behind a feature flag; purchase endpoint disabled in v1. Spending is deferred (docs/06 scope cut); the economy design in ADR-009 is unchanged and waiting to be unstubbed. |
| F-017 | KingdomEditor | Stub | Placeholder UI behind a feature flag; layout editing deferred together with spending. |
| F-018 | ShareCardExport | MVP | Export a styled share-card image of the simplified v1 kingdom: starter scene, treasury (earned coins), streak. Kingdom name only — never real names or photos. |
| F-042 | KingdomMapRustyRegions | Later | Rusty topics appear as visibly rusting regions that warm-ups polish. |

## System (not user-visible, but tracked here because they carry guarantees)

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-020 | ExerciseGeneration | MVP | Hybrid pipeline: parameterized drill templates + LLM drafts (incl. word problems with structured solution plans). Every item passes the verifier. |
| F-021 | VerificationCore | MVP | SymPy-based exact-arithmetic verifier: answer-key recomputation, MCQ well-formedness, Zahlenraum bounds, unit checks. The trust anchor of the product. |
| F-022 | SpacedScheduler | MVP | FSRS scheduling on topic mastery; deterministic; workload caps; no topic twice per day. |
| F-023 | PrereqDiagnosis | MVP | Deterministic prerequisite analysis over the taxonomy DAG: failed topic + weak prerequisite => schedule the basic. |
| F-024 | EconomyLedger | MVP | Deterministic, idempotent, event-sourced ledger executing the active bounded RewardPolicy; hard daily earn caps. TLA+-specified invariants; PBT-mirrored in code. |
| F-025 | TaxonomyService | MVP | Serves the active versioned taxonomy (topics, prerequisite edges, Zahlenraum constraints) to prompts, generators, and the scheduler. |
| F-026 | PhotoRetention | MVP | EXIF stripping, dedupe, and deletion of photo bytes after extraction + confirmation; tested retention job. |
| F-027 | LlmBoundary | MVP | The only module that talks to models. Pydantic schemas, repair-retry, provider port, injection-hardened (output fields bounded, never executed, never state-mutating). |
| F-028 | DisputePipeline | MVP | Lifecycle for verdict disputes: open -> deterministic re-adjudication -> auto-remediate (overturn) or triage queue (LLM classifies close-vs-escalate, maintainer decides) -> corpus entry -> closed. Maintainer tooling ships as the `knowdom disputes` CLI. |
| F-029 | I18nLayer | MVP | All UI strings keyed; `de` and `en` complete (CI-checked); locale from profile; math content uses fixed German conventions regardless of UI locale (ADR-006). |
| F-030 | RewardPolicy | MVP | Versioned, bounded incentive weights (effort, performance, test milestones, improvement deltas, revisits). v1 ships the default policy plus the deterministic bounds validator; the `reward_tuner` LLM adaptation is deferred to post-pilot. Improvement premium over level. |
| F-031 | PracticeReflection | MVP | The LLM reflects on the kid's history (attempts, mastery trends, prerequisite DAG) and proposes the next practice plan — e.g., division-with-remainder failing -> recap division, or multiplication even earlier. The proposal is validated (closed-set topics, DAG relevance, workload caps) before shaping the next mission; the deterministic FSRS+DAG plan (F-022/F-023) is the fallback. |
| F-045 | OfflineCache | Later | PWA caching of missions for the kitchen-table tablet with bad wifi. |

## Golden E2E flows (runtime verification drives these)

- `--flow F-001` Ingest: photo -> extraction draft -> parent confirms -> gaps appear on dashboard.
- `--flow F-012` Mission: kid PIN login -> mission -> exercises -> verdicts -> complete -> reward -> kingdom updated.
- `--flow F-014` Dispute: exercise verdict -> report -> deterministic re-adjudication -> overturn -> remediation visible to kid (no parent action at any step).
- `--flow F-016` Economy: complete mission -> earn -> treasury updates -> share card export (purchase and placement stubbed off in v1).
- `--flow F-005` Onboarding: consent -> kid profile -> PIN -> starter kingdom.
