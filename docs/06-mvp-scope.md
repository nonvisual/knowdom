# MVP Scope

Status: v1.0 — plan of record. The MVP tests one risky assumption above all: **the
parent keeps photographing**. Everything else exists to make that loop worth repeating.

## In scope (MVP)

| Feature | Acceptance criteria (Given/When/Then, abbreviated) |
| --- | --- |
| F-005 ConsentGate | Given a new family, when onboarding completes, then a ConsentRecord exists, kid PIN works, starter kingdom is granted (+100 coins, ledger entry present). |
| F-001 PhotoIngest | Given a photo of a worksheet, when uploaded, then EXIF is stripped, hash recorded, extraction job enqueued, and duplicate hash rejected. |
| F-002 ExtractionReview | Given a draft, when the parent corrects a topic tag and confirms, then only corrected items become GapRecords; photo bytes are scheduled for deletion. |
| F-025 TaxonomyService | Given the active taxonomy version, when any component requests topics, then IDs, prereqs, and Zahlenraum constraints are served and closed-set validated. |
| F-020/F-021 Generation + Verification | Given confirmed gaps, when generating a mission, then 100% of exercises pass the SymPy verifier (PBT-002 over 1,000 samples), MCQ well-formed, Zahlenraum constraints hold; rejection rate KPI recorded. |
| F-022/F-023 Scheduler + PrereqDiagnosis | Given mastery states and gaps, when assembling today's mission, then warm-up = FSRS-due topics only, workload <= 12, no topic twice, deterministic per (kid, date) (PBT-008). |
| F-010/F-011 KidLogin + KingdomHome | Given the kid profile, when the PIN is entered (exponential lockout after 5 wrong attempts), then the session opens scoped to kid endpoints only; KingdomHome shows today's mission CTA and streak status; a closed mid-mission session resumes the same mission (deterministic per (kid, date)). |
| F-012/F-013 DailyMission + ExerciseRunner | Given a mission, when the kid answers, then verdicts are deterministic (PBT-011), one retry with hint, then reveal with steps; attempts + latency persisted. |
| F-014 VerdictFeedback + Report Verdict | Given any verdict, when Report is pressed, then a VerdictDispute opens with frozen context and enters deterministic re-adjudication immediately (no parent action). |
| F-006/F-028 Dispute pipeline | Given a kid files a dispute and the answer is symbolically equivalent to the key, when re-adjudication runs, then the verdict is overturned automatically (no parent or model decision involved), remediation runs (PBT-014 invariants), a kid-facing correction notice is queued, and a corpus regression test exists before close; LLM triage can only close or escalate (PBT-018). |
| F-007 InterventionSignals | Given versioned thresholds, when underlying data crosses one (streak break, completion drop, non-improving topic, retry spike, dispute-rate rise), then the signal fires with a concrete suggested action in both locales; no signal without a data-backed cause (PBT-020). |
| F-024/F-030 Economy + RewardPolicy | Given any sequence of earn/spend/refund events (bounded model) and any policy reachable through the bounds validator, then all docs/04 ledger invariants hold; duplicates rejected; grants within per-event and daily caps (PBT-019); TLA+ spec checks clean in TLC. |
| F-015 RewardMoment | Given completed missions, when coins are earned, then grants follow the default RewardPolicy with daily caps and balance never negative; reward moments animate after ledger commit. |
| F-016/F-017 Shop + KingdomEditor | **Stubbed in v1**: placeholder UI behind a feature flag, purchase endpoint disabled. Spending is deferred (planning-review scope cut); ADR-009 economy design unchanged, waiting to be unstubbed post-pilot. |
| F-031 PracticeReflection | Given the kid's attempt history and mastery trends, when the reflection job runs, then the proposal either fully validates (closed-set topics, DAG-relevant, within workload cap) and shapes the next mission's practice block, or is rejected entirely and the deterministic FSRS+DAG fallback runs (PBT-021). |
| F-032 WeeklyDigest | Given a week of structured data, when the digest job runs, then the parent receives a locale-complete summary whose figures come from deterministic templates with LLM connective prose only (PBT-022), covering progress, points earned, weak topics, and recommendations. |
| F-018 ShareCardExport | Given the simplified v1 kingdom (starter scene, treasury, streak), when exporting, then a share-card image renders (PBT-013) with kingdom name only — no real names, no photos, no PII. |
| F-026 PhotoRetention | Given confirmed/discarded artifacts past the retention window, when the retention job runs, then photo bytes are gone (tested) and derived data remains. |
| F-029 I18nLayer | Given either locale, when any route renders, then no missing keys (PBT-015); math content uses fixed German notation under both locales. |
| F-027 LlmBoundary | Given any model response crossing the boundary, when validation runs, then it passes the strict Pydantic schema (bounded field lengths) or triggers repair-retry (<= 2) then failure; no model SDK call exists outside `services/llm/` (import-linter + AST check in CI); outputs never mutate state, economy, or grading. |

## Out of scope (explicit, again)

Deutsch and every other subject; social features beyond the share card; free-text
answers; kid-facing chat; offline; native apps; multi-Bundesland packs; more than one
kid per family; school/B2B distribution; gamified streak-repair purchases (coins can
never buy back a missed day); **coin spending** (earning, ledger, and treasury are
real; DecorationShop and KingdomEditor are flagged stubs).

## KPIs

Product (pilot, per family/kid):

| KPI | Target | Measures |
| --- | --- | --- |
| Parent-loop adherence | >= 3 ingestion sessions/week for 4 consecutive weeks | the riskiest assumption |
| Kid engagement | >= 3 completed missions/week | the loop is worth doing |
| Extraction precision | >= 95% of confirmed items accepted unchanged by the parent | vision quality bar |
| Verdict correctness | 100% of shipped answer keys correct | release blocker if violated |
| **Disputed-verdict rate** | <= 1% of verdicts disputed | trust temperature |
| **Verifier escape rate** | <= 0.1% of verdicts overturned, trending to 0; every escape has a regression test within 48h | the trust architecture working |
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
| 0 — Foundation | 1–2 | Repo scaffolding, all Step-2 gates live, import contracts, i18n parity check, `knowdom` CLI skeleton, TLA+ specs + TLC job, fake-LLM fixtures, Hypothesis harness with first properties against stubs, taxonomy v0.1 authored and reviewed. No feature code yet. |
| 1 — Ingestion | 3–4 | F-001/F-002/F-026 end to end with the real provider chosen from the bake-off, F-005 onboarding, parent dashboard (F-003/F-004). Dogfood begins with the founder's kid: real photos, real corrections. |
| 2 — Training | 5–6 | F-020..F-024 generation + verification + scheduling + grading, F-010..F-014 kid loop, F-028 disputes (re-adjudicator + LLM triage + `knowdom disputes` CLI), F-030 default reward policy, F-007 intervention signals, F-031 reflection, F-032 weekly digest, economy (earning + treasury), simplified kingdom + share card; shop/editor stubbed off. |
| 3 — Dogfood | 7–10 | Founder family daily use; KPI dashboard; dispute pipeline exercised for real. |
| 4 — Pilot | 11–14 | 3–5 families, consented, same region; weekly KPI review; kill/pivot decision. |

Honesty note: 6 build weeks at ~50% verification overhead is ambitious for one
agent-operator pair; the phase gates are the correction mechanism — scope cuts come from
the Later list, never from the verification layer.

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
- [ ] Photo retention job verified against real artifacts
- [ ] EU inference provider confirmed (ADR-002 criteria)
- [ ] DPIA-lite document written and reviewed
- [ ] No third-party trackers / analytics without consent
- [ ] Data export + delete path for pilot families works (tested)
