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
| F-001 | PhotoIngest | MVP | Parent takes an identifier-free photo, previews the whole page and confirms no visible PII before upload; if unsuitable, retake. M2 adds optional on-device crop/mask: preview original locally, compare the exact final preprocessed upload image, and attest all relevant work remains legible before upload. Only approved bytes leave the device. EXIF stripped on-device and server-side, received bytes deduped by hash, EU-region extraction job enqueued. Count eligible capture opportunities. No manual problem entry. |
| F-002 | ExtractionReview | MVP | One-action confirmation only for complete, legible, unambiguous drafts with mapped topics; uncertain/missing items permit correction of existing extracted fields, retake as a new artifact, or discard, never typing missing problems or manually reprocessing the same upload. Confirmation gives a topic/next-practice receipt linked to a parent-visible result. Partial credit reduces gap severity; confirmation gates changes to the kid's record. |
| F-005 | ConsentGate | MVP | Onboarding: parent account, kid profile, consent record, PIN setup, initial kingdom grant, then a schoolwork photo as the first task. One-time tablet pairing code, parent-approved kingdom name (suggest-from-list + blocklist + length cap), PWA install guidance (push channel, iOS 16.4+). No first mission before parent-confirmed photographed schoolwork. |
| F-007 | InterventionSignals | MVP | Proactive parent alerts with concrete suggested actions when something is off: broken ingestion streak, mission completion dropping, a topic not improving despite practice (prerequisite gap?), retry/frustration spikes, rising dispute rate. Deterministic, versioned thresholds; in-app alerts feeding the F-032 weekly digest. |
| F-008 | AccountRecovery | MVP | Parent password reset via email; kid PIN-lockout recovery via parent re-auth — no support path needed. |
| F-009 | DataErasureExport | MVP | Full family data export (JSON) and erasure, tested against running jobs so late results cannot recreate deleted data — a pilot-blocking legal path. |
| F-032 | WeeklyDigest | MVP | First-pilot weekly progress summary rendered entirely from deterministic locale templates over a stored snapshot: mastery deltas, distinct practice days, default/extra completions separately, points, weak topics, signals and recommendations. LLM connective prose is deferred. |

### Kid-facing

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-010 | KidLogin | MVP | Avatar + 4-digit PIN on a shared tablet; rate-limited with lockout; PIN-lockout recovery via parent re-auth (F-008); German UI. |
| F-011 | KingdomHome | MVP | Before first schoolwork confirmation show a waiting state; afterward show a simple home with mission call-to-action, treasury/earned coins, streak, and basic progress stats. No customizable kingdom or visual kingdom scene in MVP. |
| F-012 | DailyMission | MVP | Default bounded daily mission (~10 min, 10–12 distinct verified exercises, <=12), then optional kid-initiated extras. Start/resume and submit are idempotent under concurrency; unfinished extras close at Europe/Berlin midnight; same-day extra attempts do not advance FSRS. First mission waits for parent-confirmed photographed schoolwork; even one mapped item (right or wrong) produces 12 similar, varied verified exercises on that topic, not generic placement. Shared daily earn cap applies. |
| F-013 | ExerciseRunner | MVP | Renders multiple choice, numeric, fraction keypad or value+unit. [Staged numeric layout](15-staged-answers.md) requires intermediate entries before the final answer. Records attempts and latency per exercise submission. |
| F-014 | VerdictFeedback | MVP | Correct/incorrect verdict with one guided retry, then a step-by-step reveal; **Report Verdict button** files a dispute (reason picker, rate-limited) with full context attached. |
| F-015 | RewardMoment | MVP | Coin animation on mission completion and weekly streak milestones (streaks count scheduled school days and freeze during vacation/illness); deterministic grant rules from the default RewardPolicy (adaptive tuning deferred — ADR-009 scope note). |

### System (not user-visible, but tracked here because they carry guarantees)

| ID | Name | Status | Summary |
| --- | --- | --- | --- |
| F-020 | ExerciseGeneration | MVP | Verified parameterized drills and vetted word-problem templates in the first pilot. LLM drill drafting and scenario slot filling are deferred pending separate evidence. Every item passes the verifier. |
| F-021 | VerificationCore | MVP | SymPy-based exact-arithmetic verifier: answer keys derived only here (generators emit operands and structure — the draft schema has no key field), per-exercise acceptance-policy checks, MCQ well-formedness with near-miss distractor classes, Zahlenraum bounds, unit checks, deterministic readability gates. The trust anchor of the product. |
| F-022 | SpacedScheduler | MVP | FSRS scheduling on topic mastery; deterministic; per-mission exercise cap and at most one block per topic (multiple distinct exercises per block); Europe/Berlin day boundary and overdueness backlog. Same-topic attempts do not advance FSRS more than once per day; extra missions can reuse topics without same-day FSRS advancement or exceeding shared daily earn caps. |
| F-023 | PrereqDiagnosis | MVP | Deterministic prerequisite analysis over the taxonomy DAG: failed topic + weak prerequisite => schedule the basic. |
| F-024 | EconomyLedger | MVP | Deterministic, idempotent, event-sourced ledger executing the active bounded RewardPolicy; hard daily earn caps. TLA+-specified invariants; PBT-mirrored in code. |
| F-025 | TaxonomyService | MVP | Serves the active versioned taxonomy (topics, prerequisite edges, Zahlenraum constraints) to prompts, generators, and the scheduler. |
| F-026 | PhotoRetention | MVP | Immediate duplicate deletion, discard unreviewed drafts at upload+1 hour, and hard expiry of temporary photos/drafts at that deadline even during stalled jobs. The sweep purges temporary payloads and issues one expiry notice. |
| F-027 | LlmBoundary | MVP | The only module that talks to models. Pydantic schemas, repair-retry, injection-hardened provider port; M1 selects an OpenAI API vision-extraction adapter and model by configuration, with a deterministic fake for E2E. No live schoolwork-image call until the actual OpenAI route is verified EU-region; pre-upload removal of visible identifiers remains mandatory. Other providers require port-compatible adapters, not app changes. |
| F-028 | DisputePipeline | MVP | Re-adjudicate against the frozen acceptance rule: auto-remediate only a recorded rejection of an answer the rule accepts. Suspected wording/policy defects and unresolved cases go to a maintainer, never the parent; corpus entry before close. LLM classification remains deferred. |
| F-029 | I18nLayer | MVP | All UI strings keyed; `de` and `en` complete (CI-checked); locale from profile; math content uses fixed German conventions regardless of UI locale (ADR-006). |
| F-030 | RewardPolicy | MVP | Versioned, bounded incentive weights (effort, performance, test milestones, improvement deltas, revisits). v1 ships the default policy plus the deterministic bounds validator; the `reward_tuner` LLM adaptation is deferred to post-pilot. Improvement premium over level. |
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
| F-031 | PracticeReflection | Later | Deferred from the first pilot. If reinstated, LLM proposals based on attempts/mastery/DAG must pass closed-set topic, relevance and workload validation; deterministic FSRS+DAG remains the fallback. |
| F-045 | OfflineCache | Later | PWA caching of missions for the kitchen-table tablet with bad wifi. |

## Golden E2E flows (runtime verification drives these)

- `--flow F-001` Whole loop: synthetic photo -> usable extraction draft -> parent confirms and sees topic/timing receipt -> kid completes next targeted practice -> parent sees linked result. Also exercise incomplete-draft/retake path and M2 local crop/mask before upload.
- `--flow F-012` Mission: kid PIN login -> daily mission -> exercises -> verdicts -> complete -> reward -> home stats updated -> optional extra mission.
- `--flow F-014` Dispute: exercise verdict -> report -> frozen-rule re-adjudication -> accepted answer overturned and remediated, or suspected policy defect sent to maintainer; parent never triages.
- `--flow F-024` Economy: complete mission -> earn -> treasury updates (earning and treasury in v1).
- `--flow F-005` Onboarding: consent -> kid profile -> PIN -> starter grant -> identifier-free schoolwork photo prompt -> waiting state until parent confirms that photo; unsuitable photos require retake.
