# MVP Scope

Status: v1.0 — plan of record. The MVP tests one risky assumption above all: **the
parent keeps photographing**. Everything else exists to make that loop worth repeating.

## In scope (MVP)

| Feature | Acceptance criteria (Given/When/Then, abbreviated) |
| --- | --- |
| F-008 AccountRecovery | Given a forgotten password or locked kid PIN, single-use email recovery or parent re-auth restores the appropriate access. |
| F-009 DataErasureExport | Given parent re-auth, export includes only the family's data. Erasure removes family data; an extraction already running cannot commit late results or recreate rows/objects. |
| F-033 Notifications | Given channel preferences and a due reminder, deliver once via installed PWA push or the opted-in parent email fallback. Honor the after-school schedule, opt-outs, and the Europe/Berlin day boundary. |
| F-005 ConsentGate | Given a new family, when onboarding completes, then a ConsentRecord exists, pairing and PIN work, the kingdom name passes moderation, install guidance is shown, and the starter kingdom is granted (+100 coins, ledger entry present). The first task prompts a schoolwork photo; the kid waits for parent confirmation of a photographed result before the first mission. |
| F-001 PhotoIngest | Given a worksheet, M1 asks the parent to frame visible identifiers out and preview an unedited photo; unsuitable shots are retaken. M2 adds optional on-device crop/mask: the parent compares the locally previewed original with the final preprocessed upload image and confirms all relevant problems/marks remain legible. EXIF is removed on-device and again on the server; only parent-approved final bytes are transmitted, hashed/deduped and enqueued for EU-region extraction. No problem-entry fallback. Count eligible schoolwork opportunities including those not uploaded. |
| F-002 ExtractionReview | [Confirm each page](17-worksheet-practice.md) with at least one usable included row. Pool pages before practice starts. |
| F-003 WeakTopicsDashboard | [Four stages](18-parent-dashboard.md): session results, active-time calendar, localized progress insights and historical advice. |
| F-025 TaxonomyService | Given the active taxonomy version, when any component requests topics, then IDs, prereqs, and Zahlenraum constraints are served and closed-set validated. |
| F-025/F-020/F-021/F-013 M2 mathematics | Every [required topic and method](16-m2-mathematics.md) has verified practice, difficulty variants, grading and feedback evidence. All four operations include mental and guided semi-written practice; A4–A6 also require written working. |
| F-020/F-021 Generation + Verification | Given confirmed gaps, when generating a mission from verified templates, then the publication gate admits only verified exercises, PBT-002 finds zero counterexamples in 1,000 sampled cases and template golden cases pass, MCQ well-formed, Zahlenraum constraints hold. LLM drill drafting and its rejection-rate KPI are post-pilot. |
| F-022/F-023 Scheduler + PrereqDiagnosis | Given eligible confirmed schoolwork, each Fresh or Reinforcement mission contains 12 distinct verified exercises. The recipes reserve slots for FSRS-due reviews and fill unavailable slots from eligible material. Fresh covers the oldest eight pending pages at most. Reinforcement uses previously practised pages only. Each topic appears in at most one block, and a started mission is stable across re-entry (PBT-008). A first mission requires a parent-confirmed photographed result. A single mapped item, correct or incorrect, supplies 12 varied exercises on that topic. Same-topic attempts do not advance FSRS more than once per day. |
| F-010/F-011 KidLogin + KingdomHome | Given the kid profile, when the PIN is entered (exponential lockout after 5 wrong attempts), the session opens scoped to kid endpoints only. The kingdom home shows the saved coin balance and both Fresh and Reinforcement cards on every successful load. Unavailable choices are disabled and explain how to unlock them. Resume comes first during an unfinished mission and both choices wait until completion. Lock or expiry clears the unlocked view; after signing in again an unfinished mission resumes unchanged. Kingdom customization remains out of scope. |
| F-012/F-013 DailyMission + ExerciseRunner | After completion, the child can choose Fresh for unpracticed worksheets or Reinforcement for previously used worksheets. Concurrent starts share one active mission; replay returns the original mission, even after completion. Every unfinished mission resumes across Europe/Berlin midnight. Only the day's first mission advances FSRS on its original date. Retried submissions return the persisted verdict and reward; the Berlin completion-day cap is atomic across missions and never stops practice. Deterministic verdicts (PBT-011), hint/retry, reveal, attempts and latency remain recorded. |
| F-013 Guided calculation | For [A3 division](15-staged-answers.md), enter both partial quotients before the total. Check all three together. A correct total with wrong working gets one guided retry, then reveal on failure. |
| F-014 VerdictFeedback + Report Verdict | A child can report any verdict, choose a reason, and continue practicing once the report is acknowledged. |
| F-028 Dispute pipeline | M1 stores exercise feedback with the frozen attempt context, once per attempt. Reports do not change results, progress, or rewards. Resolution and model-driven processing are deferred ([DEC-027](09-decision-log.md#dec-027--collect-exercise-feedback-without-resolving-reports-in-m1)). |
| F-007 InterventionSignals | Given versioned thresholds, when underlying data crosses one (streak break, completion drop, non-improving topic, retry spike, dispute-rate rise), then the signal fires with a concrete suggested action in both locales; no signal without a data-backed cause (PBT-020). |
| F-024/F-030 Economy + RewardPolicy | Given any sequence of earn/spend/refund events (bounded model) and the default validated policy, then all docs/04 ledger invariants hold; duplicates rejected; grants within per-event and daily caps (PBT-019); TLA+ spec checks clean in TLC. |
| F-015 RewardMoment | Completed missions award 10 base coins for all-new pages, 7 for a mix and 5 for review, plus existing bonuses, under the shared daily cap (DEC-044). A page is new the first mission that uses it. Completion shows the committed award separately from the saved balance and offers another mission or a return home. A new positive award can animate after ledger commit, respecting reduced motion; reopening a saved result does not celebrate again. Streak milestones use scheduled school days and freeze during vacation or illness. |
| F-016/F-017 Shop + KingdomEditor | **Stubbed in v1**: placeholder UI behind a feature flag, purchase endpoint disabled. Spending is deferred (planning-review scope cut); ADR-009 economy design unchanged, waiting to be unstubbed post-pilot. |
| F-031 PracticeReflection | The pilot uses the [worksheet recipes](17-worksheet-practice.md). Reflection and prerequisite planning are deferred. If introduced later, proposals must fully validate or be rejected (PBT-021). |
| F-032 WeeklyDigest | Given a week of structured data, send a locale-complete deterministic template summary of progress, points, weak topics, recommendations, distinct practice days, and separate default/extra completions. Store the source snapshot; LLM connective prose is post-pilot. |
| F-026 PhotoRetention | Delete duplicates immediately. At upload+1 hour, reject reads and writes to temporary photos and raw drafts even if extraction stalls. The sweep purges temporary payloads and auto-discards unreviewed worksheets with a once-only notice (local inbox in M1). |
| F-029 I18nLayer | Given either locale, when any route renders, then no missing keys (PBT-015); math content uses fixed German notation under both locales. |
| F-027 LlmBoundary | Any model response must pass strict bounded Pydantic validation or bounded retry then failure; no model SDK outside `services/llm/` and no model-driven state/economy/grading. M1 selects an OpenAI API vision-extraction adapter and model through configuration, with a deterministic fake for local/E2E. Verify the configured OpenAI processing route is EU-region **before** a live identifier-free synthetic-image extraction smoke test at M1; zero-data-retention alone is insufficient. Provider changes use the port and revalidation, not app-specific code. Real-family photos still need separate pilot gates. |

## Out of scope (explicit, again)

The [local synthetic AI-teacher trial](19-ai-teacher.md) exercises numeric
drafting and reflection separately from the pilot. Its
[decision record](decisions/DEC-I132-ai-teacher.md) does not activate either
feature for pilot families.

Deutsch and every other subject; social features and share-card export; free-text
answers; kid-facing chat; offline; native apps; multi-Bundesland packs; more than one
kid per family; school/B2B distribution; gamified streak-repair purchases (coins can
never buy back a missed day); **coin spending** (earning, ledger, and treasury are
real; DecorationShop and KingdomEditor are flagged stubs). LLM-assisted dispute
triage (F-006) remains deferred, as do first-pilot LLM digest
prose, LLM drill drafting and F-031 reflection (DEC-003).

## KPIs

Product (pilot, per family/kid):

| KPI | Target | Measures |
| --- | --- | --- |
| Parent-loop adherence | >= 3 ingestion sessions/week in pilot weeks 3–6, reported by test, homework, and class-work tier; also report captured/eligible schoolwork opportunities, including zero-upload weeks | the riskiest assumption without hiding missed opportunities |
| Kid engagement | >= 3 default completed missions/week in pilot weeks 3–6; report extra completions and distinct practice days separately | the loop is worth doing without extras inflating adherence |
| Parent capture and review time | Median <= 60 seconds of active time per document, tracked by tier and correction count | capture, confirm and correct burden |
| Extraction quality | On independently labeled complete documents, report omitted/detected items, wrong answer transcriptions, incorrect marks/topic mappings, abstentions, retake share and item count by artifact tier and resolution, with document/item denominators | vision quality bar; accepted-unchanged is review behavior, not accuracy |
| Teacher-mark accuracy | Report correct mark readings over independently labeled marked items, by tier and resolution; include misses and abstentions | distinguishes mark reading from transcription |
| Verdict correctness | 100% of shipped answer keys correct | release blocker if violated |
| **Dispute filing rate** | <= 1% of verdicts disputed | trust temperature |
| **Verifier escape rate (detected lower bound)** | Report total verdicts, audit sample size, audit-found escapes, dispute-found escapes and deduplicated confirmed escapes separately. Detected escapes / verdicts is a lower bound, not an estimated true escape rate; zero in a small audit cannot demonstrate <= 0.1%. Every escape has a regression within 48h. | trust evidence without false precision |
| Generation rejection rate (post-pilot) | < 20% of LLM drafts rejected by the verifier when enabled | generation quality bar (fix prompts, never loosen the verifier) |

The 0.1% true escape-rate ambition remains a long-term safety objective, not a
claim this pilot's 1% audit can establish. Pre-register reporting windows and
the random-audit method before inspecting verdicts.

Engineering (weekly):

| KPI | Target |
| --- | --- |
| Auto-merge rate | ~70% of PRs Tier 1 |
| Revert rate | < 2% of merged PRs |
| `knowdom check` duration | Aim for < 30s weekly; the [fast gate](05-verification-charter.md#fast-local-loop) warns at 40s and fails at 90s |
| LLM cost per active kid per month | <= EUR 0.30 (ADR-008 instrumentation); alert at EUR 1 = premium fallback engaged |

## Pilot plan

| Phase | Weeks | Contents |
| --- | --- | --- |
| 0 — Foundation | 1–2 | Scaffold the CLI, gates, TLC job, fake-LLM fixtures, and Hypothesis harness. Select the pilot Bundesland and review taxonomy v0.1 before exit. These prerequisites support the first photographed full-loop demo, not a standalone user-facing milestone. |
| 0.5 — Manual validation | 1–3 | Founder and two families try human-led photo review and deterministic weekly summaries through an approved private channel (not problem-entry UI). Collect consent before real worksheets and apply retention/redaction rules. Independently label complete documents, log eligible opportunities, review burden and time, and follow each confirmation through the kid's next targeted practice to a parent-visible result. |
| 1 — First photographed loop (M1) | Re-estimate | Locally start the app and Postgres through documented `knowdom` commands with a seeded synthetic family, fake extraction adapter and local-only inspectable email delivery if auth needs it. One synthetic identifier-free, unedited schoolwork photo -> parent confirmation -> 12 verified same-topic kid exercises -> linked parent result, surviving restart/re-entry. Separately verify the OpenAI API extraction route is EU-region and smoke-test its configured adapter with a synthetic image before M1 exit. Onboarding, retention, erasure, dispute, ledger and model boundary accompany this first slice; no generic placement. See [vertical milestones](12-mvp-vertical-milestones.md). |
| 2 — Real-world breadth and repeat use (M2–M3) | Re-estimate | Optional local crop/mask, multi-page/uncertain schoolwork and new-photo retake -> verified varied practice; then subsequent photos, FSRS, optional extras, disputes and bounded rewards across days. The same full loop stays runnable and recorded after each checkpoint. Choose a provider only after the consented, processed-image bake-off and EU-route proof. |
| 3 — Dogfood readiness (M4) | Re-estimate | Add F-007 signals, deterministic F-032 digest and F-033 reminders around the photographed loop; defer F-031. Check KPI denominators, full-loop golden flow, legal gates and dispute handling before real-family application use. |
| 4 — Pilot | 6-week cohort after gates | Three to five consented families in one region. Pre-register cohort weeks 1–2 as onboarding and novelty, and assess sustained adherence and engagement over cohort weeks 3–6 against the KPI targets. |

The former ingestion-then-trust-core week estimates do not apply to a vertical
photo-first delivery sequence; re-estimate Phases 1–3 rather than promising
an unverified schedule. Phase gates determine when real families can use the
application and when the cohort can start.

## Risk register

| Risk | L | I | Mitigation |
| --- | --- | --- | --- |
| Parent stops photographing | M | fatal | one-minute loop, test-trigger ritual, dogfood KPI from week 3 |
| Kid-handwriting extraction too noisy | M | high | parent confirmation gate; tiered artifact trust; bake-off before committing to a provider; prompt a new photo rather than requiring problem transcription |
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
- Independently labeled extraction quality below the pre-registered artifact-tier
  threshold → narrow to printed Klassenarbeiten before anything else; set the
  threshold before inspecting pilot results.
- Detected escapes exceed 0.5% of verdicts after week 8 → freeze feature work;
  fewer detections do not establish the true rate.

## Legal checklist for pilot (blocking Phase 4)

- [ ] Written parental consent per family (template reviewed)
- [ ] ConsentRecord entities complete and exportable
- [ ] Bake-off consent separately recorded and names masked in shared images
- [ ] Photo retention job verified against real artifacts
- [ ] EU-region inference provider and actual processing route confirmed (ADR-002 criteria); pre-upload identifier-free framing or on-device crop/mask demonstrated
- [ ] Hard upload+1-hour photo expiry verified with stalled extraction; late worker results after family erasure cannot recreate data
- [ ] Full document extraction evaluation, eligible-opportunity denominator, and schoolwork-to-practice-to-parent-result evidence recorded
- [ ] Postgres concurrent starts, retry submissions, and shared earn cap verified
- [ ] DPIA-lite document written and reviewed
- [ ] No third-party trackers / analytics without consent
- [ ] Data export + delete path for pilot families works (tested)
