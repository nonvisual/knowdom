# Open Decisions and Review Disposition

Status: v1.0 — created 2026-12-13 from the two reviews of record:
[external design review](reviews/2026-12-13-mvp-design-review.md) and
[independent review](reviews/2026-12-13-independent-review.md). Each row records the
decision taken; the owner can veto any "Adopted" row by PR against this file (Tier 3:
it changes what ships). "Deferred" rows carry their trigger.

## A. External review decisions (its section 10, dependency order)

| ID | Decision | Ref | Decision taken | Status | Landed in |
| --- | --- | --- | --- | --- | --- |
| D-01 | Notification channels + install onboarding | A1 | F-033 Notifications: parent web push (installed PWA; iOS 16.4+ constraint documented) with email fallback, weekly "any new schoolwork?" nudge, kid after-school reminder at a parent-controlled time; PWA install guidance in F-005 | Adopted | docs/02, docs/03, docs/06 |
| D-02 | Cold start | A3 | Day-1 placement mission (~12 mixed A-domain exercises) seeds baseline mastery and gives the parent a first dashboard signal; the loop never dead-ends | Adopted | docs/03, docs/04 |
| D-03 | Answer-equivalence policy | B1 | Per-exercise `acceptance` spec (equality mode `exact_form` / `value_equivalent` / `canonical_form_required`, unit set, formatting tolerance); per-topic defaults in the taxonomy; PBT-011 extended to equivalence classes | Adopted | docs/03, docs/07, docs/05 |
| D-04 | Word-problem semantics | B3 | v1 word problems are slot-templates: the template owns the problem-to-plan mapping, the LLM fills scenario slots (names/objects/quantities in validated ranges); free drafts with cross-model check deferred to v1.x; boundary stated honestly | Adopted | docs/01, docs/03 |
| D-05 | Template key independence | B4 | Generators emit operands/structure only — no key field on the draft schema; keys derived solely by the independent verifier path; golden human-reviewed samples per template | Adopted | docs/03, docs/05, docs/06 |
| D-06 | Readability + distractors | B5 | Deterministic readability gates at the verifier boundary (sentence length, grade-4 wordlist, fixed names); near-miss distractor classes as taxonomy data; weekly 5-item human audit; "validated" redefined as math-valid AND age-appropriate | Adopted | AGENTS.md, docs/03, docs/07 |
| D-07 | Escape-rate survivorship | B6 | Weekly random 1% verdict audit using de-identified payloads reviewed by the maintainer; audit-found escapes reported next to disputed ones; dispute cooldown after 3 dismissed disputes | Adopted | docs/05, docs/06 |
| D-08 | Bake-off variables | B7 | Resolution as a bake-off variable (1024/1536/2048, default 1536 until measured — 1024 is ~87 DPI on A4); fixtures from 2–3 consented children; teacher-mark reading accuracy as a separate metric | Adopted | ADR-008, docs/05, docs/06 |
| D-09 | Retention numbers | D1 | Review timeout and hard photo/draft expiry one hour after upload per [DEC-020](09-decision-log.md#dec-020--one-hour-worksheet-review-window-and-local-expiry-notices); `RejectedDuplicate` deletes immediately | Adopted | docs/04, docs/03 |
| D-10 | Refund-vs-spent policy | C13 | Compensation capped at the current balance: debt forgiven, never negative, never retroactively invalidating spends; encoded in the TLA+ spec | Adopted | docs/03, docs/04 |
| D-11 | Mission timing + timezone | C1/C2 | Lazy assembly on first open; immutable once started; mid-day confirmation affects tomorrow; day boundary Europe/Berlin; attempts recorded on submit only | Adopted | docs/03, docs/04 |
| D-12 | Streak rules | C3 | Scheduled school days only; vacation/illness freeze (sick kids are never punished); weekly milestone coins | Adopted | docs/03, docs/04, F-015 |
| D-13 | Gap lifecycle + backlog | C4/C9 | Gap closes at an FSRS stability threshold (two Good ratings >= N days apart); severity = recency-weighted failure count; priority = severity x overdueness; backlog carries the remainder | Adopted | docs/03 |
| D-14 | Difficulty bands | C5 | Bands as taxonomy data (parameter ranges per band per topic); generators tag bands; ramping reads bands | Adopted | docs/07, docs/03 |
| D-15 | Parent-side flows | C6/C16 | F-008 AccountRecovery (password reset, PIN recovery), F-009 DataErasureExport (tested — pilot blocker), F-002 manual-entry fallback, F-005 pairing code + kingdom-name moderation | Adopted | docs/02, docs/03, docs/06 |
| D-16 | Homework correctness authority | C10 | System-computed (transcribed answer vs. verifier-derived key), parent confirms; the parent gate catches transcription errors | Adopted | docs/03 |
| D-17 | Multi-page + partial credit | C11/C12 | `Document` grouping entity, one review session per document; partial-credit items become gaps at reduced severity | Adopted | docs/03 |
| D-18 | School successes as signal | C8/A7 | Confirmed-correct items boost FSRS stability (capped, one step per artifact); light mixed-review block for gapless days | Adopted | docs/03, docs/04 |
| D-19 | Coin pacing / catalog prices | C14 | Deferred with the shop stub: pacing and pricing tiers are designed at unstubbing time (post-pilot), so a moderately engaged kid gets a meaningful purchase every 1–2 weeks | Deferred | ADR-009 |
| D-20 | Scope cuts + phase split | G1/G2 | F-018 ShareCardExport -> Later (v1 kingdom is styled to be screenshot-worthy; zero render infra); F-004 ProgressTimeline -> Later (F-003 + weekly digest cover pilot needs); Phase 2 = trust core only, insights/digest/signals/notifications polish in the dogfood phase | Adopted | docs/02, docs/06 |
| D-21 | Wizard-of-Oz parallel track | G3 | Phase 0.5 (weeks 1–3, zero code): founder + 2 families, approved private capture, manual extraction, weekly summary — validates adherence, review burden, and the one-minute budget before the automation exists | Adopted | docs/06 |
| D-22 | Tier reclassification | B8 | Trust-critical frontend folders (`features/mission`, `features/exercise`) and exercise template data are Tier 2, never Tier 1 auto-merge; lists updated in both AGENTS.md and docs/05 | Adopted | AGENTS.md, docs/05 |

Additional external-review findings adopted: positioning section (A5); per-tier
adherence + precision model (A2); parent review-duration KPI and review-UI pattern
(A4); pilot extended to 6 weeks with novelty pre-registration (A6); name-on-sheet
scrubbing + bake-off consent rows (D2); kingdom-name moderation (D3); copyright risk
row (D4); engagement-decay risk row (E1); verdict math recomputed at KPI cadence (E2);
mechanical fixes F1–F11; Bundesland as a Phase-0 exit criterion (G4).

## B. Independent review findings (head 4ccc298)

| ID | Finding | Severity | Disposition |
| --- | --- | --- | --- |
| R-B1 | F-003/F-004 MVP without acceptance rows | Blocking | F-003 row added to docs/06; F-004 moved to Later per D-20 — no acceptance row required, and Phase 1 updated |
| R-B2 | Escape-rate KPI named three ways; collision with the 1% metric | Blocking | Canonical: **verifier escape rate** (0.1%, disputed + audit-found) and **dispute filing rate** (1%, trust temperature); fixed in docs/01, docs/05, docs/06, README |
| R-B3 | Ledger invariant contradiction (ADR-005 vs docs/04 vs PBT-009); initial-grant double-count | Blocking | Initial grant is an earn-type entry; canonical inequality `cumulative_spend <= cumulative_earn` (earn includes the initial grant); daily caps and the compensation cap added to ADR-005's invariant list; PBT-009 and docs/04 aligned |
| R-S1 | ADR-003 job list stale | Suggestion | Job list rewritten: extraction, generation, dispute triage, reflection, digest, notifications, retention |
| R-S2 | F-027 mapped to two modules | Suggestion | F-ID dropped from the frontend `src/api` comment in docs/03 |
| R-S3 | Loose effort-only one-liners | Suggestion | AGENTS.md and docs/01 one-liners reworded |
| R-S4 | Golden-flow range overclaims | Suggestion | docs/05 reworded to the five docs/02 flows (same as external F2) |
| R-S5 | Tier-3 paths vs layout; AGENTS tier summary drift | Suggestion | `services/verification/` added to the layout; AGENTS Tier 3 gains `specs/` and the >800-line trigger |
| R-S6 | Phase 2 traceability (F-006, F-015 unnamed) | Suggestion | Phase rows now name them |
| R-S7 | Dispute close-transition wording vs rule 1 | Suggestion | Clause added in ADR-002 and docs/04: the close transition is executed by the deterministic pipeline consuming the classification |

## C. UI PR evidence

An independent verification subagent drives the local UI against synthetic
fixtures and publishes a video on the PR. The charter defines the attachment and
artifact-link routes. Capture and publication belong to the UI PR workflow when
Phase 0 scaffolds the CLI and CI.

## D. Issue #7 pilot-readiness disposition

[DEC-003](09-decision-log.md#dec-003--pilot-readiness-contracts-for-capture-practice-grading-and-privacy)
supersedes the pilot-facing assumptions in D-04 (LLM scenario slots), D-07
(interpretation of the 1% verdict audit), D-08 (provider legality before
the bake-off), D-09 (absolute expiry while jobs stall), D-11 (unfinished
extras at midnight), and the earlier F-031/F-032 scope. The historical
rows above remain intact; current contracts live in docs/02–06. Grading
replay uses the frozen acceptance rule, not permissive value equivalence.

## E. Photo-first cold start

[DEC-005](09-decision-log.md#dec-005--confirmed-schoolwork-before-the-first-mission)
supersedes D-02's generic placement choice. Its manual-entry fallback was
subsequently superseded by
[DEC-006](09-decision-log.md#dec-006--photo-only-capture-with-staged-on-device-pii-controls):
onboarding starts with a photo; retake an unsuitable shot, and M2 adds optional
on-device crop/mask controls. The first mission waits for confirmation of the
photographed schoolwork; only then can gapless mixed review begin. Historical
D-15's manual-entry fallback is likewise superseded. The historical rows above
remain intact as an audit record; no parent types missing worksheet problems
for the MVP.

## Maintenance

- New decisions and review dispositions append rows here; entries are append-only
  (the verification-debt log pattern from docs/05).
- Vetoing an adopted row is a Tier 3 PR that changes this file and the docs it names.
