# Design Review — 2026-12-13 (external, review of record)

Provenance: external review of the planning baseline, provided by the project owner on
2026-12-13 and adopted as the review of record for PR #2. Reviewed state: commit
`4ccc298` — before F-031/F-032 and the economy scope cut, which landed in `0ffb74a`;
differences from what this text describes are dispositioned in
[docs/08-open-decisions.md](../08-open-decisions.md). Kept verbatim as the audit trail;
line numbers and paths it cites refer to `4ccc298`.

---

All 7 docs plus README and AGENTS.md read and cross-checked. The repo is pre-code (planning phase), so this is a design review at exactly the right moment. Here is the full report.

---

# Knowdom MVP & Design Review — Full Report

**Scope:** [01-product-vision](/Users/vladimirfux/Repositories/knowledom/docs/01-product-vision.md), [02-feature-map](/Users/vladimirfux/Repositories/knowledom/docs/02-feature-map.md), [03-system-design](/Users/vladimirfux/Repositories/knowledom/docs/03-system-design.md), [04-statecharts](/Users/vladimirfux/Repositories/knowledom/docs/04-statecharts.md), [05-verification-charter](/Users/vladimirfux/Repositories/knowledom/docs/05-verification-charter.md), [06-mvp-scope](/Users/vladimirfux/Repositories/knowledom/docs/06-mvp-scope.md), [07-curriculum-taxonomy](/Users/vladimirfux/Repositories/knowledom/docs/07-curriculum-taxonomy.md), plus [README](/Users/vladimirfux/Repositories/knowledom/README.md) and [AGENTS.md](/Users/vladimirfux/Repositories/knowledom/AGENTS.md).

**Method:** cross-document consistency check (KPIs vs. mechanisms, statecharts vs. data model vs. feature map), assumption stress-testing (frequency, quality, cost, effort), and adversarial reading of the trust architecture itself — where does "verified" not mean what the docs claim.

---

## 1. Executive summary

The documentation set is **unusually strong**: internally disciplined, honest about uncertainty (risk register, kill criteria, open questions), and built around a genuinely differentiated thesis (deterministic core + dispute-driven escape rate). I found no fatal flaw in the architecture. The weak points cluster in three places:

1. **The product mechanics around the two loops are underspecified.** The docs are meticulous about *how verdicts are computed* and nearly silent about *how the loop is triggered and sustained*: no notification channel anywhere, no cold-start path, no streak definition, no gap-closure criteria, no vacation/backlog policy. The riskiest assumption (parent keeps photographing) has no delivery mechanism specified at all.
2. **Two specific places where the trust guarantee is overclaimed.** Word problems: the verifier checks the solution plan's arithmetic, not whether the plan answers the question the text asks. Answer comparison: a SymPy-perfect answer key can still produce a wrong verdict if the *equivalence policy* (2/4 vs. 1/2, 25 cm vs. 0,25 m) is unspecified — and it is. These are precisely the "app tells a 9-year-old they're wrong when they were right" events the whole architecture exists to prevent.
3. **The MVP is over-scoped relative to its own KPIs**, and Phase 2 concentrates the trust-critical core plus the entire engagement meta-game into 2 weeks. There are clean cut candidates that don't touch the verification layer.

**Top 5 issues (detail below):**

| # | Finding | Severity |
|---|---|---|
| 1 | No notification/trigger design exists anywhere in the docs (B1) | Blocker |
| 2 | Answer-acceptance/equivalence policy undefined — the largest silent-escape class (B2) | Blocker |
| 3 | Word-problem semantic alignment is unverifiable by the current pipeline (B3) | Blocker |
| 4 | Photo retention has two holes: `AwaitingParentReview` has no max age; `RejectedDuplicate` never deletes bytes (D1) | Blocker |
| 5 | Cold start / empty mission undefined — day-1 kid experience is a dead end on paper (A3) | Blocker |

---

## 2. What the docs get right (worth keeping explicitly)

- **The escape-rate KPI with forced regression-test closure** (docs/04 §4, docs/06) is a genuinely novel trust loop. "An overturn cannot be closed without a passing corpus test" is a strong, mechanically checkable invariant.
- **Deterministic core purity** (no IO, injected clock/RNG, AGENTS rule 2) is what makes the PBT catalog credible rather than decorative.
- **ADR-008's constraint order** (legal → quality → cost) and running the bake-off at *post-resize* pipeline resolution so cost optimization can't silently eat the trust KPI — excellent discipline.
- **All kid answers structured, no free text** — the single decision that makes deterministic grading plausible.
- **Honest framing everywhere**: ADR-005 admits TLA+ is partly a learning exercise; docs/06 has a honesty note on schedule risk; kill criteria are numeric.
- **ADR-006** (fixed German math notation regardless of UI locale) pre-empts a real grading bug class.

The critique below is offered in that spirit: the skeleton is right; these are the gaps that will hurt if they surface during Phase 1–2 instead of now.

---

## 3. Product-strategy challenges (A)

### A1. The trigger has no delivery mechanism — the riskiest assumption has no feature
The vision's loop step 1 is "the Klassenarbeit comes home / homework lands on the table" — an *external* trigger. But habit research and the docs' own KPI (≥3 sessions/week sustained for 4 weeks) both say an unprompted app loses to kitchen-table friction. Search the entire doc set: there is **no notification, reminder, or nudge concept anywhere**. The only trace is a transition label, "AwaitingParentReview : parent notified" (docs/04:58) — notified *how*?

This matters more than it looks: you chose PWA-only, and iOS web push requires the PWA to be installed to the home screen (iOS 16.4+). A parent who photographs at the kitchen table but never installs has *no reachable channel*. The parent loop — the thing the MVP exists to test — currently has no delivery design.

**Recommendation:** Decide now and add a feature (F-046 or similar): parent channel (web push if installed, email fallback — you already have email infrastructure needs for the Later F-044 weekly report), kid channel (after-school reminder on the installed tablet PWA, parent-controlled schedule), and a weekly "any new schoolwork?" nudge. Also specify install-onboarding as part of F-005 (the tablet-provisioning gap, C6, is related).

### A2. Ingestion frequency math doesn't close without the noisiest tiers
The KPI requires ≥3 ingestion sessions/week. Cadence by tier: Klassenarbeiten come home roughly every 2–4 weeks; homework is stated as *weekly* cadence (docs/01:84-85); Schulheft pages are daily but "noisiest." So the 3×/week target is achievable **only via the tiers with the worst extraction quality** — the same tiers where parent correction burden threatens the one-minute budget (A4). The docs never state the expected session mix. If the plan silently relies on Schulheft photos, the extraction-precision risk register row is understated: it's not "M/high," it's structural to the adherence KPI.

**Recommendation:** Add a per-tier adherence expectation table to docs/06, and a per-tier precision target (the ≥95% is stated as one number; Klassenarbeit-with-teacher-marks and Schulheft-handwriting are different problems). If the honest mix is "1 test + 2 homework/week," say so and size the review burden accordingly.

### A3. Cold start is undefined — day 1 is a dead end on paper
Mission assembly is "warm-up = FSRS-due topics, practice = open gaps" (docs/03:309-310). On day 1 there are no FSRS states and no gaps: the mission function returns empty. The docs never specify what the kid sees before the first confirmed artifact — or even that the kid loop *gates* on the first artifact. Related sub-questions, all unanswered: is the mission assembled lazily on first open or by a morning job? Does the kid who opens the app in the morning and gets an empty mission get a real one after the parent confirms a photo that evening?

**Recommendation:** Specify one of: (a) initial placement mission (~12 mixed exercises over the A-domain, establishing baseline mastery — my preference, it also seeds FSRS and gives the parent a first dashboard signal), or (b) kid loop locked until first confirmed artifact, with the kingdom scene and a "waiting for your first sheet" state. Write the choice into docs/04 §1 invariants.

### A4. The "under one minute" parent budget is asserted, never designed or measured
The parent persona promises "under one minute per session" (docs/01:47-49), and the review UX is the entire gate of the record. But: a 20-item Klassenarbeit at 95% precision means ~1 correction per page; at 80% (the kill threshold is only *below* 80!) it's 4+ corrections. What does the review UI actually look like — item list with tap-to-fix? Does the minute include taking the photo? And **session duration is not a KPI** — docs/06 measures adherence count, not time-per-review, so budget violation would be invisible until the loop dies.

**Recommendation:** (1) Instrument time-from-open-to-confirm and add it to the KPI table with a target (<60s median). (2) Specify the review UI pattern in F-002 (grouped by proposed verdict, one-gesture confirm for the common all-good case). (3) Note that extraction precision below ~97% is effectively a parent-time KPI, not just a quality KPI.

### A5. Competitive positioning is absent
German Grundschule families already use free, well-adopted tools — ANTON is free and everywhere; bettermarks/Sofatutor/Duden Learnattack are established paid products. Nothing in docs/01 answers "why not ANTON?" The answer exists and is good — ANTON requires the family to *know* what to train; Knowdom diagnoses from real schoolwork and coordinates training to the actual curriculum — but it's nowhere written, and the pilot pitch, consent conversations, and eventual pricing all need it.

**Recommendation:** Add a short "Positioning" section to docs/01: diagnosis-from-actual-schoolwork (no other consumer app does this), trust architecture as a parent-visible feature, effort economy. It also sharpens the pilot kill decision: if families churn to ANTON after the novelty, the differentiator failed, not the loop.

### A6. A 4-week pilot cannot distinguish habit from novelty
Phase 4 is 4 weeks of kid engagement measurement (docs/06:63). A new kingdom + coins will drive ≥3 missions/week for a month on novelty almost regardless of product quality. The KPI will likely pass and tell you little.

**Recommendation:** Plan the pilot as 6+ weeks, or explicitly label weeks 1–2 as novelty and score weeks 3–4 only; better, pre-register the expectation "engagement decays X% from week 2 to 4; above Y% retention is the signal."

### A7. The strong kid gets nothing
Gaps only come from failures; warm-up only from in-app FSRS history. A kid who aces the Klassenarbeit gets an empty or repetitive mission. This is a deliberate gap-focus, but combined with C8 (school successes unused as signal), a quarter of your pilot families could experience the app as "not for us."

**Recommendation:** at minimum, use confirmed-correct items as mastery signal (C8); optionally define a light "mixed review" filler block for gapless days.

---

## 4. Trust-architecture challenges (B) — where "verified" overclaims

This is the heart of the product, so it deserves the hardest look. The core insight (docs/01 §core-insight) is right. But the guarantee as *documented* has four holes.

### B2 → B3 ordering note
I'll take them in order of danger to a child.

### B1. Answer-equivalence policy is undefined — the largest silent-escape class
A verdict = (key, kid answer, comparison). The docs guarantee the key (SymPy-verified) and determinism of the comparison (PBT-011) — but never the *semantics* of the comparison:

- Is `2/4` correct when the key is `1/2`? Mathematically equal, and SymPy would say yes. But for a "Kürzen/Erweitern" topic (D3), the *point* of the exercise is the simplified form — equivalence acceptance defeats the exercise. One global policy cannot fit all topics.
- Is `25 cm` correct when the key is `0,25 m`? For a B-domain conversion exercise, no; for a quantity answer, yes.
- Leading zeros? `07`? Spaces? `1 000` with a German thousands-space?

Every one of these is a wrong-verdict-in-front-of-a-9-year-old event that **no amount of answer-key verification prevents** — the key is perfect; the comparison is the bug. This is exactly the failure class the dispute pipeline exists to catch, which means you'd be discovering the policy empirically, one upset kid at a time.

**Recommendation:** Add an `acceptance` spec to the Exercise schema (per exercise, generated with the key): equality mode (`exact_form` | `value_equivalent` | `canonical_form_required`), allowed unit set, formatting tolerance. Extend PBT-011 from "same input → same verdict" to "equivalence-class table holds." Make the fraction/unit policies per-topic defaults in the taxonomy constraints (docs/07) so generators emit them. This is a Tier-3-grade spec decision and it's cheap to make now.

### B3. Word problems: the verifier cannot check text↔plan correspondence
The trust pipeline (docs/03:293-299) requires LLM drafts to carry a structured solution plan, then "the verifier evaluates the plan with exact arithmetic; the answer key is the computed result." That verifies the plan is *internally consistent*. It cannot verify the plan **answers the question the problem text asks**. A Textaufgabe that asks "wie viele Äpfel bleiben übrig" with a plan that computes the total passes verification at 100% and ships a mathematically impeccable exercise whose correct answer is wrong *relative to its own text*. SymPy checks arithmetic; semantic alignment of German prose to a typed plan is outside its reach entirely.

The docs' claim "every exercise a kid can see passed the SymPy verifier" (AGENTS rule 4, docs/01:22-24) is therefore true but **overclaimed for the LLM-drafted word-problem share**: passed ≠ semantically correct.

**Recommendation (pick a combination):**
1. **Cross-model check at generation time:** a second model call reads (problem text, plan) and must confirm correspondence; mismatch → regenerate → template fallback. Cheap, batchable, probabilistic-but-fail-closed.
2. **Constrained word problems in v1:** template word problems with scenario slots (names, objects, quantities parameterized); LLM fills slots only. The template *owns* the problem↔plan mapping; the LLM owns variety. This restores the guarantee structurally.
3. Human audit sample of word-problem drafts per topic in the pilot.
At minimum, docs/01/03/05 must state the boundary honestly: verification covers mathematical validity and (for templates) problem↔plan alignment; drafted Textaufgaben carry a residual semantic risk mitigated by X.

### B4. Template verification has a tautology risk
For templates, PBT-002 asserts "answer key equals the SymPy-verifier's computed result." If the generator computes the key and the verifier recomputes via the *same code path* (or shares the bug), the property holds vacuously — a correlated error passes both. PBT-002 as written doesn't distinguish "independently recomputed" from "re-derived from the same arithmetic."

**Recommendation:** Specify in F-021 that template generators emit *operands and structure only*; the key is always derived by the independent verifier path (SymPy evaluation of the emitted structure). Forbid the generator from supplying a key at all (schema-level). Then PBT-002 is a real cross-check. Add golden human-reviewed samples per template as ground truth.

### B5. Distractor quality and readability are outside the verification net
MCQ checks are "exactly one correct, distinct distractors" (PBT-003). A distractor set {5, 999, 0.001} is well-formed and pedagogically worthless. Likewise, an LLM draft can be mathematically perfect and **linguistically wrong for a 9-year-old** — sentence length, vocabulary, scenario content (nothing constrains scenario appropriateness; injection corpus covers adversarial input, not age-appropriate output). Principle 6 says kids see "structured, validated payloads" — but validated currently means *math-valid*. For this product, validated must mean math-valid **and** age-appropriate **and** German-grade-level-readable. Only the first is machine-checked.

**Recommendation:** (1) Deterministic drafting constraints: sentence-length bound, vocabulary from a grade-4 wordlist, character names from a fixed set — all checkable without a model, all enforceable at the verifier boundary. (2) Distractor policy per topic (near-miss classes: off-by-place-value, wrong operation, unit error) as taxonomy data. (3) A weekly human audit sample of drafts (pilot-scale: 5 items/week is minutes). Add "age-appropriateness" explicitly to the principle-6 definition of validated.

### B6. Escape-rate measurement has a survivorship problem — silent escapes are invisible
The KPI is "verdicts overturned / verdicts disputed." A 9-year-old who is told "wrong" twice in a row, with a parent not watching, will often just accept it. The denominator only counts kids confident enough to press Report. The 1% disputed-rate target could be met while actual wrong-verdicts run higher. At pilot scale (~2,000–4,000 verdicts across families in a month), 0.1% is also just 2–4 events — statistically nearly unmeasurable.

**Recommendation:** Add a cheap audit: a random ~1% sample of verdicts surfaces weekly to the parent queue as a 30-second spot-check (or: all verdicts on the kid's *first* wrong answer of each mission get extra scrutiny in dogfood). Report both "escaped-and-disputed" and "escaped-and-audit-found" rates. Also expect and monitor dispute spam (a kid disputing every "wrong") — it inflates the denominator and burdens the parent; a kid-side cooldown after 3 dismissed disputes is a design decision to make explicitly.

### B7. Extraction: 1024 px is ~87 DPI on A4, and the bake-off runs on N=1 handwriting
The client preprocessing (ADR-008 rule 2) resizes to ≤1024 px longest edge. A4 at 1024 px ≈ **3.45 px/mm ≈ 87 DPI**. Printed worksheet text lands around 12–14 px tall; a 9-year-old's handwriting is 28–40 px with ~1 mm strokes (~3.4 px). That is marginal-to-poor for reliable transcription — and you also need to read *teacher marks* (small, red, angled). The constraint order in ADR-008 says quality beats cost — but the 1024 number itself looks cost-driven and is never justified against quality. Second problem: the bake-off fixture set is "the pilot kid's sheets" (docs/05:99-100) — a single child's handwriting. The provider chosen for extracting the founder's kid may be the wrong provider for five other kids.

**Recommendation:** Make resolution an explicit bake-off variable (1024 vs. 1536 vs. 2048; the cost delta at your volumes is cents — measure it with the ADR-008 instrumentation). Extend the fixture set to 2–3 children's sheets (consented; local-only as already specified). Measure **teacher-mark reading accuracy separately** from item transcription — it's a distinct failure mode that gates the "gold tier" premise. Also decide the dedupe implication (C7).

### B8. Verdict-adjacent *frontend* is Tier 1 auto-merge
Auto-merge tiers classify by path: `frontend/features/**` is Tier 1. VerdictFeedback, ExerciseRunner, DailyMission are feature folders. A display regression — "Richtig" rendered for an incorrect verdict — would auto-merge unless an E2E golden flow happens to catch the exact mutation. The tier table has the right idea for backend trust code (grading/verify are Tier 3) but the *presentation* of verdicts to kids is semantically equally trust-critical.

**Recommendation:** Tier by semantic risk, not only path: add `features/mission`, `features/exercise` (or a documented list of trust-critical feature folders) to the Tier 2/3 path lists in docs/05. Same argument applies to exercise template data: a pedagogically wrong-but-mathematically valid template passes all gates; consider template data Tier 2 minimum.

---

## 5. Loop-mechanics specification gaps (C) — decisions needed before Phase 2

These are all "the code will have to pick a behavior; the docs should pick it first" items:

| # | Gap | Question to answer | My default recommendation |
|---|---|---|---|
| C1 | **Mission timing & determinism contradiction** | docs/04:36-37 says the mission is "deterministic for (kid, date), re-entry resumes the same mission"; docs/04:61-62 has `Confirmed → GapsComputed → MissionPlanUpdated`. If a photo confirms mid-day, does today's running mission change? | Mission is assembled lazily on first open and **immutable once started**; gap events affect tomorrow's assembly. Write it as an invariant. |
| C2 | **"Day" timezone** | Determinism per (kid, date) — date in UTC would reset missions at 23:00 CET. | Europe/Berlin, explicitly, in the scheduling docs. |
| C3 | **Streak definition** | Length? Reset on miss? Weekends? What happens across 6-week Sommerferien and sick days? Also inconsistent: docs/03:331 "streak day +5" vs F-015 "streak milestones" (docs/02:40). | Streak counts scheduled school days only; freezes for vacation/illness (prevents punishing sick kids); coins at milestones (weekly), aligning F-015 and docs/03. |
| C4 | **Gap lifecycle** | GapRecord has "opened/closed" — close criteria? Severity semantics? Priority order among open gaps when >12 exercises worth? | Close = topic reaches an FSRS stability threshold (e.g., two consecutive in-app Good ratings ≥ N days apart); severity = failure count recency-weighted; priority = severity × FSRS-due-ness. |
| C5 | **Difficulty model** | "Difficulty ramps within each block" (docs/03:311) — from what? No difficulty parameter exists in the taxonomy, Exercise entity, or templates. | Difficulty bands as taxonomy data (parameter ranges per band per topic); drafts tagged with band; ramping reads bands. |
| C6 | **Tablet provisioning** | Parent onboards on phone; kid uses shared tablet. How does the tablet get a family-authenticated session? Also: parent password reset, and kid-PIN-lockout recovery (docs/04 lockout after 5 — a locked-out kid needs a parent flow). | One-time pairing code from the parent phone; PIN recovery via parent re-auth. Add to F-005/F-010 acceptance criteria. |
| C7 | **Dedupe determinism** | Dedupe hashes *received* (preprocessed) bytes; "optional contrast boost" (ADR-008) makes preprocessing potentially nondeterministic → same photo, two hashes, duplicate slips through. | Make preprocessing a deterministic function of input bytes (drop "optional," make contrast auto-detected deterministically); document that dedupe is on post-preprocess bytes. |
| C8 | **School successes are wasted signal** | Only confirmed failures create gaps. Confirmed *correct* items — teacher-verified evidence of mastery — are discarded. Warm-up then trains topics the kid demonstrably knows. | Use confirmed-correct items to initialize/boost FSRS stability (capped, e.g., max one step up per artifact). The gold tier should feed both directions. |
| C9 | **FSRS backlog policy** | After illness/vacation, weeks of topics come due; the ≤12 cap silently drops most. Which? | Define: due-topics sorted by FSRS overdueness; cap per mission; carry remainder. State it in F-022. |
| C10 | **Homework correctness authority** | ExtractionItem carries "teacher mark" — homework has none. Who decides correct/incorrect: the system (deterministic check of transcribed answer vs. computed key, parent confirms) or the parent? | The former; state it explicitly in the ingestion pipeline description — it's implied but never said, and it changes extraction's error surface (transcription errors become wrong correctness attributions that the parent gate must catch). |
| C11 | **Multi-page artifacts** | Klassenarbeiten are 2–4 pages; ingestion and dedupe are per-photo. No document grouping exists in the data model. | A `Document` grouping entity over PhotoArtifacts; one review session per document. |
| C12 | **Partial-credit items** | German math tests often score per-item points; a half-right item is common. Binary correct/incorrect mapping is asserted, never justified. | Either mark items with partial points as "partial → treated as gap with reduced severity," or exclude them and say so. Decide before F-002 UI is built. |
| C13 | **Economy refund vs. already-spent** | docs/04:102-104: remediation "appends compensating entries," invariant `balance >= 0`, `spend <= earnings + grant`. If coins from an overturned verdict were already spent, a refund entry that reduces earnings can violate both invariants retroactively. | Policy: compensation is capped at current balance (forgiven debt, never negative); never retroactively invalidates spends. Encode in the TLA+ spec — TLC will force *some* answer; choose it in the product docs first. |
| C14 | **Coin pacing / price level** | ~50–80 coins/day typical earn; shop catalog prices unspecified; nothing bounds how fast the kingdom "completes." | Define weekly earn budget and catalog pricing tiers so a moderately engaged kid gets a meaningful purchase every ~1–2 weeks. Kingdom completion kills the loop. |
| C15 | **Mission resumption semantics** | Kid closes app mid-exercise (docs/04:31 covers re-entry) — does an unanswered exercise re-show? An answered-but-unsubmitted one? | Attempt records on submit only; resume re-renders from the mission plan; deterministic per (kid, date) makes this safe. State it. |
| C16 | **Missing parent-side flows in the feature map** | Password reset, account/family deletion (the legal checklist requires a *tested* export + delete path — docs/06:98 — but no feature ID carries it), manual-entry fallback (named in the risk register, absent from docs/02), extraction-failure surfacing UX. | Add feature IDs (or fold into F-005/F-002 with acceptance criteria). The erasure path being undocumented while being a pilot-blocking legal item is a docs gap, not just a code task. |

---

## 6. Privacy & legal gaps (D)

### D1. Two concrete retention holes
- **`AwaitingParentReview` has no max age.** The invariant (docs/04:76-77) bounds photo bytes to `Uploaded..AwaitingParentReview` "plus the retention window after Confirmed/Discarded" — an unreviewed draft can hold the photo **forever**, which is exactly the photo-retention promise broken. A busy parent forgetting a review = indefinite PII retention.
- **`RejectedDuplicate` is an orphan state.** docs/04:53 shows `Uploaded → RejectedDuplicate` with no outgoing transition. As drawn, duplicate-rejected photo bytes are never deleted.

Also: no *numeric* retention window is stated anywhere ("retention deadline" is a field, not a duration).

**Recommendation:** `AwaitingParentReview` gains a timeout (e.g., 7 days → auto-discard + notify); `RejectedDuplicate → PhotoDeleted` (or dedupe before storing bytes); state the window (24h post-confirmation is generous) in F-026 and the statechart.

### D2. The kid's name is *in the image*, not in the EXIF
EXIF stripping handles metadata, but German schoolwork has the child's name written on the sheet. The vision provider processes it; worse, `ExtractionDraft.raw (bounded)` (docs/03, data model) could transcribe and persist the name into derived data — directly contradicting "no kid-identifying data in logs or analytics" (AGENTS rule 5). Similarly, the provider bake-off sends each photo to *multiple* candidate providers — consent and the DPIA-lite must cover that specifically.

**Recommendation:** Extraction prompt explicitly instructs to never transcribe personal names; a deterministic PII-pattern scrubber runs over `raw` before persistence; raw-draft retention tied to photo deletion (currently unspecified — C-adjacent gap); DPIA-lite checklist gains "bake-off multi-provider processing" and "name-on-sheet" rows.

### D3. Kingdom name is free text that gets exported as an image
"Share cards carry kingdom names, never real names" (docs/01:104, F-018) — but the kingdom name *is* the kid-chosen display name (Kid entity, docs/03 data model). A kid can type their real name, a slur, or anything else, and it renders into a shareable image leaving your system. This is user-generated content with zero moderation specified.

**Recommendation:** Parent-approved name selection at F-005 (suggest-from-list + free text with blocklist + length cap). Cheap, and it closes the one active PII export surface.

### D4. Textbook copyright (low for MVP, note it)
Confirmed problem text is derived from copyrighted Schulbuch/Klassenarbeit sheets and retained indefinitely. Private pilot use is defensible; a commercial product storing publisher problem text at scale is a legal gray zone. One sentence in the risk register now; a real decision before scale.

---

## 7. Economy & engagement design gaps (E)

Mostly covered in C3/C8/C13/C14 plus:

- **E1. Kingdom sufficiency is an untested hypothesis with no fallback.** v1 kingdom = shop + placement + share card. No collection sets, no progression, no narrative arcs (all parked in v2). The engagement KPI rides entirely on this. I'm not asking you to build more — I'm flagging that docs/06's risk register has no "kid engagement decays" row at all, despite it being the second-pillar assumption. Add the row with the intended mitigation (content variety cadence, weekly catalog drops as a cheap dopamine lever).
- **E2. The trust-narrative math assumes 5 days/week, the success bar is 3.** docs/01:37-38 computes 2,000 verdicts/year at 10×5×40; docs/06 targets ≥3 missions/week (≈1,200/year). Not an error, but the "20 wrong moments" story should be recomputed at the KPI you actually target, or the tension noted — it changes the escape-rate denominator you'll really observe.

---

## 8. Engineering & doc-consistency findings (F) — mechanical, with references

| # | Finding | Where | Fix |
|---|---|---|---|
| F1 | Tests: AGENTS.md mandates co-location ("test_foo.py beside foo.py"), docs/05 agrees ("Tests co-located with source"), but the monorepo layout shows `backend/tests/` as a separate tree | [docs/03-system-design.md](/Users/vladimirfux/Repositories/knowledom/docs/03-system-design.md) layout vs [AGENTS.md](/Users/vladimirfux/Repositories/knowledom/AGENTS.md) Style | Pick one (co-location wins, per two docs vs. one); fix the tree. |
| F2 | Golden flows: docs/05 says "golden flows per feature ID (`--flow F-001..F-018`)" — implying ~18 flows; docs/02 defines exactly 5 | [docs/05:104](/Users/vladimirfux/Repositories/knowledom/docs/05-verification-charter.md) vs [docs/02:63-67](/Users/vladimirfux/Repositories/knowledom/docs/02-feature-map.md) | State: 5 golden flows + broader per-feature E2E coverage. |
| F3 | Streak grant wording conflicts | docs/03:331 vs docs/02:40 (C3) | Align after the C3 decision. |
| F4 | SQLite dev parity vs procrastinate: ADR-003 is Postgres-backed queueing; procrastinate is Postgres-only (it's the library's core design — LISTEN/NOTIFY, SKIP LOCKED). "Local dev: SQLite parity profile" cannot include the worker/queue | [docs/03](/Users/vladimirfux/Repositories/knowledom/docs/03-system-design.md) ADR-003 + Runtime section | Dev = local Postgres (Docker) or Supabase branch; SQLite only for pure-core unit tests. |
| F5 | PBT-013 wording overclaims: "output contains no PII" — PBT can check the render *input* JSON, not rendered pixels | [docs/05:81](/Users/vladimirfux/Repositories/knowledom/docs/05-verification-charter.md) | Rephrase to input-contract property + pixel-level spot check in review. |
| F6 | docs/06:14 conflates the architectural guarantee with the sampled property: "100% of exercises pass (PBT-002 over 1,000 samples)" — PBT proves 0 failures in N samples; the 100% is by *construction* (nothing ships unverified), which is the stronger and correct claim | [docs/06](/Users/vladimirfux/Repositories/knowledom/docs/06-mvp-scope.md) | Phrase as: 100% by construction (generation gate) + 0 counterexamples in sampled PBT. |
| F7 | docs/02 has two "Status:" blocks (v1.0 header, then the MVP/Later legend also starts "Status:") | [docs/02](/Users/vladimirfux/Repositories/knowledom/docs/02-feature-map.md) | Rename second to "Legend:" |
| F8 | Currency mixing in the cost model ("$0.02–0.06 raw" then "€0.05–0.30") | docs/03 ADR-008 | Normalize to EUR. |
| F9 | Seed taxonomy: constraints promise same-denominator fraction add/sub exercises, but the D domain has no "Brüche addieren/subtrahieren" topic (D1–D5 cover concepts, D3 covers making denominators equal) | [docs/07:69 vs :79](/Users/vladimirfux/Repositories/knowledom/docs/07-curriculum-taxonomy.md) | Add D6 (or fold into D3) before v0.1 freeze. |
| F10 | E3 "Tabellen und Diagramme lesen" requires table/diagram rendering — not among the four structured answer types (mcq/numeric/fraction/quantity), and F-013 renders only those | [docs/07:70](/Users/vladimirfux/Repositories/knowledom/docs/07-curriculum-taxonomy.md) vs docs/02:38 | Either drop E3 from v0.1 or add a table-type exercise format (bigger cost — recommend dropping). |
| F11 | "Every DraftReady item references topic IDs from the closed set" is listed as a TLC-checked invariant, but it's a simple data property (PBT-006 already covers it) | [docs/04:79](/Users/vladimirfux/Repositories/knowledom/docs/04-statecharts.md) | Keep it in PBT, drop from the TLC claim list — don't let the TLA+ framing inflate coverage. |

---

## 9. MVP scope & sequencing recommendations (G)

### G1. The MVP is over-scoped relative to its own KPIs
Every docs/06 KPI is measurable without: **F-018 ShareCardExport** (headless-Chromium render infra, an active PII export surface, and zero KPI linkage — no social features exist to share *to*), and arguably **F-017 KingdomEditor** (shop + fixed placement would carry the engagement test; free placement is polish) and **F-004 ProgressTimeline** (F-003's current-state dashboard suffices for pilot decisions). The honesty note in docs/06 already permits this: "scope cuts come from the Later list, never from the verification layer" — but the Later list is too thin. Moving F-017/F-018 there costs nothing in KPI coverage and cuts Phase 2 by an estimated 20–30%.

### G2. Phase 2 is the overloaded phase
Weeks 5–6 contain: generation + verification + scheduling + grading + the entire kid loop + disputes + economy + kingdom + share card. That's the trust-critical core *and* the entire engagement meta-game in two weeks. Post-G1 cuts, still consider splitting: kid loop + grading first (mission→verdict→coins minimal), kingdom polish in Phase 3 dogfood where the founder's own kid gives daily feedback.

### G3. Run a parallel Wizard-of-Oz track during Phase 0–1
The repo's thesis optimizes agent-code trust; the market's riskiest assumption is parent behavior — and it is testable with **zero code**: founder + 2 families, photos over WhatsApp, extraction by the founder manually into a sheet, weekly gap summary by email, for 3 weeks. That validates adherence, review burden, and the one-minute budget while the gates are being built. If parents won't photograph for a human doing the work by hand, no verification architecture saves the product. This is the single highest-leverage addition to docs/06.

### G4. Phase 0 sequencing nit
The bake-off (Phase 1) needs closed-set topic IDs from taxonomy v0.1 (Phase 0) — consistent — but the Bundesland choice (open question 3) gates the taxonomy, and nothing assigns it a *week*. Make it a Phase-0 exit criterion; it's currently a floating blocker.

---

## 10. Consolidated clarification list — decisions to record before Phase 2

The "clarification needs" you asked for, as a single decision list, in dependency order (my recommended default in parentheses):

1. Notification channels + install-onboarding strategy (web push w/ email fallback; weekly nudge) — **A1**
2. Cold-start mission: placement diagnostic vs. gated loop (placement diagnostic) — **A3**
3. Answer-equivalence policy per exercise/topic (`acceptance` field; per-topic defaults) — **B2**
4. Word-problem strategy: constrained templates vs. cross-model check vs. both (constrained templates + cross-check) — **B3**
5. Template key-derivation independence (generator emits operands only) — **B4**
6. Readability/distractor constraints as deterministic generation gates — **B5**
7. Bake-off variables: resolution tiers, ≥2 handwriting samples, mark-reading as separate metric — **B7**
8. Retention numbers: review timeout, post-confirmation window, raw-draft retention — **D1**
9. Refund-vs-spent policy (forgive debt, cap at balance) — **C13**
10. Mission immutability + lazy assembly + Europe/Berlin day — **C1/C2**
11. Streak rules incl. vacation freeze + milestone cadence — **C3**
12. Gap close criteria + severity + backlog priority — **C4/C9**
13. Difficulty bands in taxonomy data — **C5**
14. Tablet pairing + PIN recovery + password reset + erasure flow as features — **C6/C16**
15. Homework correctness authority (system-computed, parent-confirmed) — **C10**
16. Multi-page documents + partial-credit policy — **C11/C12**
17. School successes as mastery signal (yes, capped) — **C8**
18. Coin pacing / catalog price design — **C14**
19. Scope cuts F-017/F-018 → Later; Phase 2 split — **G1/G2**
20. Wizard-of-Oz parallel track in docs/06 — **G3**
21. Tier reclassification: trust-critical frontend folders + template data — **B8**
22. Kingdom-name moderation flow — **D3**

---

## 11. Where each fix lands

| Doc | Amendments |
|---|---|
| docs/01 | Positioning section; recompute verdict-math at KPI cadence (E2); sharpen principle 6 "validated" definition (B5); state word-problem verification boundary (B3) |
| docs/02 | New feature IDs: notifications, tablet pairing, erasure/export, manual entry; F-015 wording; legend fix (F7) |
| docs/03 | `acceptance` in Exercise schema; independent key derivation (B4); difficulty bands reference; refund policy; grant wording fix; SQLite/Postgres dev truth (F4); currency fix (F8) |
| docs/04 | Cold-start invariant; mission immutability + timezone; `AwaitingParentReview` timeout + `RejectedDuplicate` deletion path; backlog policy; vacation/streak rules |
| docs/05 | Tier path additions (B8); golden-flow count fix (F2); PBT-011 equivalence extension; PBT-013 rephrase (F5); readability gates in catalog |
| docs/06 | KPI additions (review duration, audit-found escapes); pilot length/novelty pre-registration (A6); scope cuts (G1); Wizard-of-Oz track (G3); per-tier adherence table (A2); Bundesland as Phase-0 exit criterion |
| docs/07 | D6 fraction add/sub topic (F9); E3 decision (F10); difficulty bands + acceptance defaults in constraints |

---

## 12. Bottom line

The architecture and the verification thesis are sound and unusually well-documented — I'd change nothing about the deterministic-core/LLM-boundary design. What the docs lack is everything *around* that core: the loop has no trigger design, no cold start, no streak/gap/difficulty semantics; the trust guarantee has two documented-but-unaddressed escape classes (answer equivalence, word-problem semantics) that the SymPy pipeline structurally cannot catch; and the retention statechart has two concrete holes. All of these are cheap to fix in the docs now and expensive to discover as disputes later — which, to the docs' own credit, is exactly the failure mode this whole architecture was built to drive to zero.

---

Want me to persist this? I can commit it as `docs/reviews/2026-12-13-mvp-design-review.md` (or a numbered doc if you prefer it in the 01–07 series) and/or turn the §10 decision list into `docs/08-open-decisions.md` with one ADR-style stub per decision, ready for you to fill in the chosen answers — both as PRs per repo rules.