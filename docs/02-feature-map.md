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

Legend: **MVP** = in v1 scope; **Stub** = present in v1 as a flagged placeholder with no
behavior; **Later** = designed for, out of v1; **Removed** = parked.

## MVP v1

These features ship with working behavior in v1.

### Parent-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-001 | PhotoIngest | MVP | Upload a photo of a test/homework/class-work page; EXIF stripped; dedupe by hash; job enqueued. |
| F-002 | ExtractionReview | MVP | Parent sees a concise extraction summary and confirms the accepted draft in one action; corrections are optional and available per item, not required before confirmation. Partial-credit items become gaps at reduced severity. Confirmation gates changes to the kid's record; failed extractions surface manual entry, never silent loss. |
| F-005 | ConsentGate | MVP | Onboarding: parent account, kid profile, consent record, PIN setup, initial kingdom grant. Plus: one-time tablet pairing code, parent-approved kingdom name (suggest-from-list + blocklist + length cap), PWA install guidance (push channel, iOS 16.4+). |
| F-007 | InterventionSignals | MVP | Proactive parent alerts with concrete suggested actions when something is off: broken ingestion streak, mission completion dropping, a topic not improving despite practice (prerequisite gap?), retry/frustration spikes, rising dispute rate. Deterministic, versioned thresholds; in-app alerts feeding the F-032 weekly digest. |
| F-008 | AccountRecovery | MVP | Parent password reset via email; kid PIN-lockout recovery via parent re-auth — no support path needed. |
| F-009 | DataErasureExport | MVP | Full family data export (JSON) and erasure, tested — the pilot-blocking legal path (docs/06 checklist). |
| F-032 | WeeklyDigest | MVP | LLM-written weekly progress summary from structured data: mastery deltas, missions completed, points earned, weak topics, intervention signals, recommendations. Figures come from deterministic templates; the LLM writes only connective prose, in the parent's locale; the structured snapshot is stored as the audit trail. |

### Kid-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-010 | KidLogin | MVP | Avatar + 4-digit PIN on a shared tablet; rate-limited with lockout; PIN-lockout recovery via parent re-auth (F-008); German UI. |
| F-011 | KingdomHome | MVP | Simple home with mission call-to-action, treasury/earned coins, streak, and basic progress stats. No customizable kingdom or visual kingdom scene in MVP. |
| F-012 | DailyMission | MVP | Default bounded daily mission (~10 min, <= 12 exercises), plus optional kid-initiated additional bounded missions on the same day. Warm-up on rusty topics + practice on current gaps; difficulty ramps; each ends with a summary. Each mission is immutable once started and resumable; day 1 starts with a placement mission (~12 mixed exercises) seeding baseline mastery. Daily earn caps still apply across all missions. |
| F-013 | ExerciseRunner | MVP | Renders one exercise with structured answer input: multiple choice, numeric, fraction keypad, value+unit. Records attempts and latency. |
| F-014 | VerdictFeedback | MVP | Correct/incorrect verdict with one guided retry, then a step-by-step reveal; **Report Verdict button** files a dispute (reason picker, rate-limited) with full context attached. |
| F-015 | RewardMoment | MVP | Coin animation on mission completion and weekly streak milestones (streaks count scheduled school days and freeze during vacation/illness); deterministic grant rules from the default RewardPolicy (adaptive tuning deferred — ADR-009 scope note). |

### System (not user-visible, but tracked here because they carry guarantees)

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-020 | ExerciseGeneration | MVP | Hybrid pipeline: parameterized drill templates + LLM drill drafts and bounded scenario slots in vetted word-problem templates. Every item passes the verifier. |
| F-021 | VerificationCore | MVP | SymPy-based exact-arithmetic verifier: answer keys derived only here (generators emit operands and structure — the draft schema has no key field), per-exercise acceptance-policy checks, MCQ well-formedness with near-miss distractor classes, Zahlenraum bounds, unit checks, deterministic readability gates. The trust anchor of the product. |
| F-022 | SpacedScheduler | MVP | FSRS scheduling on topic mastery; deterministic; per-mission workload caps; no repeated topic within a mission; Europe/Berlin day boundary; absence backlog sorted by overdueness with carry-over. Optional extra missions can reuse topics after the default mission, without exceeding daily earn caps. |
| F-023 | PrereqDiagnosis | MVP | Deterministic prerequisite analysis over the taxonomy DAG: failed topic + weak prerequisite => schedule the basic. |
| F-024 | EconomyLedger | MVP | Deterministic, idempotent, event-sourced ledger executing the active bounded RewardPolicy; hard daily earn caps. TLA+-specified invariants; PBT-mirrored in code. |
| F-025 | TaxonomyService | MVP | Serves the active versioned taxonomy (topics, prerequisite edges, Zahlenraum constraints) to prompts, generators, and the scheduler. |
| F-026 | PhotoRetention | MVP | Immediate duplicate deletion, transfer to discard after seven days awaiting review, and purge of photos and raw drafts within 24 hours of confirmation or discard. |
| F-027 | LlmBoundary | MVP | The only module that talks to models. Pydantic schemas, repair-retry, provider port, injection-hardened (output fields bounded, never executed, never state-mutating). |
| F-028 | DisputePipeline | MVP | Lifecycle for verdict disputes: open -> deterministic re-adjudication -> auto-remediate (overturn) or maintainer queue for unresolved cases -> corpus entry -> closed. Parents never triage. Maintainer tooling ships as the `knowdom disputes` CLI; LLM classification is deferred to F-006. |
| F-029 | I18nLayer | MVP | All UI strings keyed; `de` and `en` complete (CI-checked); locale from profile; math content uses fixed German conventions regardless of UI locale (ADR-006). |
| F-030 | RewardPolicy | MVP | Versioned, bounded incentive weights (effort, performance, test milestones, improvement deltas, revisits). v1 ships the default policy plus the deterministic bounds validator; the `reward_tuner` LLM adaptation is deferred to post-pilot. Improvement premium over level. |
| F-031 | PracticeReflection | MVP | The LLM reflects on the kid's history (attempts, mastery trends, prerequisite DAG) and proposes the next practice plan — e.g., division-with-remainder failing -> recap division, or multiplication even earlier. The proposal is validated (closed-set topics, DAG relevance, workload caps) before shaping the next mission; the deterministic FSRS+DAG plan (F-022/F-023) is the fallback. |
| F-033 | Notifications | MVP | The loop's delivery channel: parent web push when the PWA is installed (iOS 16.4+) with email fallback, weekly "any new schoolwork?" nudge, kid after-school reminder at a parent-controlled time. i18n-templated, opt-out per channel. |

## V1 placeholders (no working behavior)

These are present in v1 only as feature-flagged stubs; the actual features are
deferred. They do not imply MVP spending or kingdom customization.

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-016 | DecorationShop | Stub | Placeholder UI behind a feature flag; purchase endpoint disabled in v1. Spending is deferred (docs/06 scope cut); the economy design in ADR-009 is unchanged and waiting to be unstubbed. |
| F-017 | KingdomEditor | Stub | Placeholder UI behind a feature flag; layout editing deferred together with spending. |

## Future / later

These features are designed for but do not ship in v1.

### Parent-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-003 | WeakTopicsDashboard | Later | Parent dashboard for weak and rusty topics, including LLM-proposed weak-topic identification validated against confirmed gaps and practice history; mastery trends and prerequisite explanations. Not needed for the MVP: the F-032 digest provides the pilot's weekly summary. |
| F-004 | ProgressTimeline | Later | Mastery history view; deferred with the F-003 dashboard. The F-032 digest covers the pilot's weekly summary. |
| F-006 | DisputeTriage | Later | LLM-assisted classification for unresolved disputes (close vs escalate) after the MVP. F-028 retains immediate deterministic re-adjudication and maintainer handling of unresolved cases in MVP; parents have no triage duties. |
| F-044 | ParentWeeklyReport | Later | Email/print delivery channel for the F-032 weekly digest. |

### Kid-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-018 | ShareCardExport | Later | Headless render pipeline deferred; visual kingdom presentation and export return after the MVP. Kingdom names are parent-approved at F-005 regardless. |
| F-042 | KingdomMapRustyRegions | Later | Rusty topics appear as visibly rusting regions that warm-ups polish. |

### System

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-045 | OfflineCache | Later | PWA caching of missions for the kitchen-table tablet with bad wifi. |

## Golden E2E flows (runtime verification drives these)

- `--flow F-001` Ingest: photo -> extraction draft -> parent confirms -> gaps become available for mission planning.
- `--flow F-012` Mission: kid PIN login -> daily mission -> exercises -> verdicts -> complete -> reward -> home stats updated -> optional extra mission.
- `--flow F-014` Dispute: exercise verdict -> report -> deterministic re-adjudication -> overturn -> remediation visible to kid (no parent action at any step).
- `--flow F-024` Economy: complete mission -> earn -> treasury updates (earning and treasury in v1).
- `--flow F-005` Onboarding: consent -> kid profile -> PIN -> starter grant and simple home.
