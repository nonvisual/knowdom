# MVP Scope

Status: v1.0 — plan of record. The MVP tests one risky assumption above all: **the
parent keeps photographing**. Everything else exists to make that loop worth repeating.

## In scope (MVP)

| Feature | Acceptance criteria (Given/When/Then, abbreviated) |
| --- | --- |
| F-008 AccountRecovery | Given a forgotten password or locked kid PIN, single-use email recovery or parent re-auth restores the appropriate access. |
| F-009 DataErasureExport | Given parent re-auth, export includes only the family's data. Erasure removes family data and queued work cannot recreate it. |
| F-033 Notifications | Given channel preferences and a due reminder, deliver once via installed PWA push or the opted-in parent email fallback. Honor the after-school schedule, opt-outs, and the Europe/Berlin day boundary. |
| F-005 ConsentGate | Given a new family, when onboarding completes, then a ConsentRecord exists, pairing and PIN work, the kingdom name passes moderation, install guidance is shown, and the starter kingdom is granted (+100 coins, ledger entry present). |
| F-001 PhotoIngest | Given a photo of a worksheet, when uploaded, then EXIF is stripped, hash recorded, extraction job enqueued, and duplicate hash rejected. |
| F-002 ExtractionReview | Given a usable draft, the parent can confirm it in one action without editing each item; optional per-item corrections are available before confirmation. Confirmed errors become gaps, partial credit reduces gap severity, and correct items can boost mastery. Multi-page uploads share one review and extraction failure offers manual entry. |
| F-025 TaxonomyService | Given the active taxonomy version, when any component requests topics, then IDs, prereqs, and Zahlenraum constraints are served and closed-set validated. |
| F-020/F-021 Generation + Verification | Given confirmed gaps, when generating a mission, then the publication gate admits only verified exercises, PBT-002 finds zero counterexamples in 1,000 sampled cases and template golden cases pass, MCQ well-formed, Zahlenraum constraints hold; rejection rate KPI recorded. |
| F-022/F-023 Scheduler + PrereqDiagnosis | Given mastery states and gaps, when assembling each mission, then warm-up = FSRS-due topics only, workload <= 12 per mission, no topic twice within a mission, and the started mission is stable across re-entry (PBT-008). With no history, the first mission seeds mastery with a mixed placement block. Optional additional missions may revisit topics after the default mission. |
| F-010/F-011 KidLogin + KingdomHome | Given the kid profile, when the PIN is entered (exponential lockout after 5 wrong attempts), then the session opens scoped to kid endpoints only; home shows the mission CTA, treasury and simple streak/progress stats, with no kingdom visualization or customization; a closed mid-mission session resumes that same mission. |
| F-012/F-013 DailyMission + ExerciseRunner | Given the default mission is complete, the kid can start another bounded mission that day; each mission has a distinct identity and resumes without regeneration. When the kid answers, verdicts are deterministic (PBT-011), one retry with hint, then reveal with steps; attempts + latency persisted. Daily earn caps apply across all missions. |
| F-014 VerdictFeedback + Report Verdict | Given any verdict, when Report is pressed, then a VerdictDispute opens with frozen context and enters deterministic re-adjudication immediately (no parent action). |
| F-028 Dispute pipeline | Given a kid files a dispute and the answer is symbolically equivalent to the key, when re-adjudication runs, then the verdict is overturned automatically (no parent or model decision involved), remediation runs (PBT-014 invariants), a kid-facing correction notice is queued, and a corpus regression test exists before close. Otherwise the case goes to a maintainer, not a parent; LLM classification (F-006, PBT-018) is deferred. |
| F-007 InterventionSignals | Given versioned thresholds, when underlying data crosses one (streak break, completion drop, non-improving topic, retry spike, dispute-rate rise), then the signal fires with a concrete suggested action in both locales; no signal without a data-backed cause (PBT-020). |
| F-024/F-030 Economy + RewardPolicy | Given any sequence of earn/spend/refund events (bounded model) and the default validated policy, then all docs/04 ledger invariants hold; duplicates rejected; grants within per-event and daily caps (PBT-019); TLA+ spec checks clean in TLC. |
| F-015 RewardMoment | Given completed missions, when coins are earned, then grants follow the default RewardPolicy with daily caps and balance never negative; reward moments animate after ledger commit. Streak milestones use scheduled school days and freeze during vacation or illness. |
| F-016/F-017 Shop + KingdomEditor | **Stubbed in v1**: placeholder UI behind a feature flag, purchase endpoint disabled. Spending is deferred (planning-review scope cut); ADR-009 economy design unchanged, waiting to be unstubbed post-pilot. |
| F-031 PracticeReflection | Given the kid's attempt history and mastery trends, when the reflection job runs, then the proposal either fully validates (closed-set topics, DAG-relevant, within workload cap) and shapes the next mission's practice block, or is rejected entirely and the deterministic FSRS+DAG fallback runs (PBT-021). |
| F-032 WeeklyDigest | Given a week of structured data, when the digest job runs, then the parent receives a locale-complete summary whose figures come from deterministic templates with LLM connective prose only (PBT-022), covering progress, points earned, weak topics, and recommendations. |
| F-026 PhotoRetention | Given a duplicate, delete received bytes immediately. Auto-discard and notify after seven days awaiting review. Delete photo bytes and raw drafts within 24 hours of confirmation or discard. |
| F-029 I18nLayer | Given either locale, when any route renders, then no missing keys (PBT-015); math content uses fixed German notation under both locales. |
| F-027 LlmBoundary | Given any model response crossing the boundary, when validation runs, then it passes the strict Pydantic schema (bounded field lengths) or triggers repair-retry (<= 2) then failure; no model SDK call exists outside `services/llm/` (import-linter + AST check in CI); outputs never mutate state, economy, or grading. |

## Out of scope (explicit, again)

Deutsch and every other subject; social features and share-card export; free-text
answers; kid-facing chat; offline; native apps; multi-Bundesland packs; more than one
kid per family; school/B2B distribution; gamified streak-repair purchases (coins can
never buy back a missed day); **coin spending** (earning, ledger, and treasury are
real; DecorationShop and KingdomEditor are flagged stubs). The F-003 dashboard
(including LLM identification of weak topics) and LLM-assisted dispute triage (F-006)
are deferred; the MVP keeps deterministic topic data for missions and the weekly
digest, and the maintainer-backed verdict safety path.

## KPIs

Product (pilot, per family/kid):

| KPI | Target | Measures |
| --- | --- | --- |
| Parent-loop adherence | >= 3 ingestion sessions/week in pilot weeks 3–6, reported by test, homework, and class-work tier | the riskiest assumption |
| Kid engagement | >= 3 completed missions/week in pilot weeks 3–6 | the loop is worth doing |
| Parent capture and review time | Median <= 60 seconds of active time per document, tracked by tier and correction count | capture, confirm and correct burden |
| Extraction precision | >= 95% of reviewed items accepted unchanged, report by tier and resolution | vision quality bar |
| Teacher-mark accuracy | Report correct mark readings over reviewed marked items, by resolution | distinguishes mark reading from transcription |
| Verdict correctness | 100% of shipped answer keys correct | release blocker if violated |
| **Dispute filing rate** | <= 1% of verdicts disputed | trust temperature |
| **Verifier escape rate** | <= 0.1% confirmed escapes per verdict, deduplicated across disputes and the weekly 1% maintainer audit, trending to 0; every escape has a regression test within 48h | the trust architecture working |
| Generation rejection rate | < 20% of LLM drafts rejected by the verifier | generation quality bar (fix prompts, never loosen the verifier) |

Engineering (weekly):

| KPI | Target |
| --- | --- |
| Auto-merge rate | ~70% of PRs Tier 1 |
| Revert rate | < 2% of merged PRs |
| `knowdom check` duration | < 30s |
| LLM cost per active kid per month | <= EUR 0.30 (ADR-008 instrumentation); alert at EUR 1 = premium fallback engaged |

## Pilot plan

| Phase | Weeks | Contents |
| --- | --- | --- |
| 0 — Foundation | 1–2 | Scaffold the CLI, gates, TLC job, fake-LLM fixtures, and Hypothesis harness. Select the pilot Bundesland and review taxonomy v0.1 before exit. |
| 0.5 — Manual validation | 1–3 | Founder and two families try manual capture, review, and weekly summaries through an approved private channel. Collect consent before real worksheets and apply the retention and redaction rules. Measure weekly adherence, review burden, and time. |
| 1 — Ingestion | 3–4 | F-001/F-002/F-026 ingestion and retention (one-action review of accepted drafts), F-005 onboarding, F-008 recovery, F-009 export and erasure. Choose the provider using ADR-008's consented, redacted bake-off. |
| 2 — Trust core | 5–6 | F-020 through F-025 exercise and scheduling stack, F-010 through F-015 kid loop and rewards (optional extra missions), F-028 dispute pipeline without F-006 automation, F-027 boundary, F-029 locale parity, F-030 default policy. Home shows treasury and basic stats, no kingdom scene. F-016/F-017 remain flagged stubs. |
| 3 — Dogfood | 7–10 | Founder family uses the app daily. Ship F-007 intervention signals, F-031 reflection, F-032 digest, and F-033 reminders. Check KPI reporting and exercise dispute handling. |
| 4 — Pilot | 11–16 | Three to five consented families in one region. Pre-register weeks 1–2 as onboarding and novelty, and assess sustained adherence and engagement over weeks 3–6 against the KPI targets. |

The schedule assumes one operator and significant verification effort. Phase gates
determine when the cohort can start.

## Risk register

| Risk | L | I | Mitigation |
| --- | --- | --- | --- |
| Parent stops photographing | M | fatal | one-minute loop, test-trigger ritual, dogfood KPI from week 3 |
| Kid-handwriting extraction too noisy | M | high | parent confirmation gate; tiered artifact trust; bake-off before committing to a provider; manual-entry fallback |
| LLM drafts fail verification often | M | med | template fallback guarantees supply; rejection-rate KPI; difficulty band tuning |
| Wrong verdict in front of a kid | L | fatal | SymPy-verified keys; dispute pipeline; escape-rate KPI; Tier 3 on grading code |
| GDPR/DPIA gaps | L | high | consent records, photo retention tests, EU inference, DPIA-lite before pilot |
| Goodhart gaming (reward farming) | M | low | nothing to spend coins on in v1 (shop stubbed); hard per-event and daily earn caps; verified outcomes only (verifier-checked exercises, parent-confirmed tests); improvement weighting; anomaly review |
| Kid dispute spam (farming verdicts) | M | low | rate-limited disputes; overturns only via deterministic re-adjudication or a maintainer — LLM output and insistence cannot overturn |
| Kid engagement decays | M | high | track weekly completion through the novelty period and rotate verified mission templates during dogfood |
| Copyrighted material | L | med | retain only derived learning records after the photo window and keep worksheet images out of public evidence |
| Single-operator bandwidth | H | med | phase gates; agent volume is the point of the repo — auto-merge tiering is what makes it survivable |

## Kill / pivot criteria

- Parent adherence < 1 ingestion/week after dogfood week 4 → re-think the loop
  (test-triggered campaigns only? teacher-email ingest?).
- Extraction precision < 80% on real photos → narrow to printed Klassenarbeiten before
  anything else.
- Escape rate > 0.5% after week 8 → freeze feature work; the trust architecture is not
  yet doing its job.

## Legal checklist for pilot (blocking Phase 4)

- [ ] Written parental consent per family (template reviewed)
- [ ] ConsentRecord entities complete and exportable
- [ ] Bake-off consent separately recorded and names masked in shared images
- [ ] Photo retention job verified against real artifacts
- [ ] EU inference provider confirmed (ADR-002 criteria)
- [ ] DPIA-lite document written and reviewed
- [ ] No third-party trackers / analytics without consent
- [ ] Data export + delete path for pilot families works (tested)
