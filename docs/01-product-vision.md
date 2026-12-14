# Product Vision

Status: v1.0 — refined through interrogation, 2026-12-13. This document is the product
source of truth. Changes are PRs against this file.

## One-liner

A learning companion for German Grundschule families: photograph what happened in school,
train the gaps with short in-app missions, keep rusty topics warm with spaced repetition,
and let the kid build a kingdom that grows with how they practice.

## The loop

1. **Trigger.** A Klassenarbeit comes home for a parent signature, or the daily homework
   lands on the kitchen table. Onboarding's first task is to photograph that
   schoolwork (tests, homework, class work), framing visible identifiers
   outside the shot. M2 adds optional on-device crop/mask tools before upload.
   If a safe photo cannot be made, retake it; without a confirmed photo, the
   kid waits rather than starting generic placement exercises.
2. **Extraction.** The system extracts what the kid got right and wrong, mapped onto the
   frozen curriculum taxonomy ([docs/07](07-curriculum-taxonomy.md)). The parent reviews
    and confirms accepted drafts in one action, correcting individual items only
    when needed — nothing enters the kid's record unconfirmed.
3. **Diagnosis.** Confirmed failures are attributed to taxonomy topics; prerequisite
   analysis checks whether a *basic* underneath the failed topic is missing, and an LLM
   reflects on the kid's full history to propose the next practice plan —
   division-with-remainder failing may mean recapping division, or multiplication even
   earlier. Proposals are validated against the taxonomy and workload caps before they
   shape missions (F-031).
4. **Training.** After the parent confirms schoolwork, the kid's first
   mission targets its topics. The kid does a bounded default daily mission
   in-app (~10 min), with
    optional additional bounded missions on the same day: warm-up on rusty topics
    plus practice on current gaps. Exercises are generated from a hybrid pipeline
   (parameterized templates + LLM drafts), and **every answer key is SymPy-verified
   before a kid ever sees the exercise**. Word problems are slot-templates in v1: the
   template owns the problem-to-plan mapping and the LLM fills variety slots — SymPy
   can verify arithmetic but not that German prose matches a plan, so the mapping is
   made structural instead of checked (the honest boundary, docs/03).
   Some exercises require working: in [guided division](15-staged-answers.md)
   the child enters partial quotients before giving the final answer.
5. **Verdict.** Answers are auto-graded by the deterministic core. Incorrect answers get
   one retry with a hint, then a step-by-step reveal. A **report button** lets the kid
   dispute any verdict. Disputes are re-adjudicated deterministically first (exact
   symbolic equivalence against the verified answer key — most cases resolve
    instantly); unresolved cases go to a maintainer in v1, with LLM-assisted
    classification deferred — **never to the parent**, who has no triage duties.
    Every overturned verdict becomes a
   regression test (see KPIs).
6. **Memory.** Mastery per topic updates on an FSRS spaced-repetition schedule; weak
   topics resurface automatically until they stay warm.
7. **Kingdom.** Coins are earned through a flexible, bounded incentive model — effort,
   verified performance (exercise results, parent-confirmed test outcomes, improvement
   deltas), and revisiting rusty topics; v1 ships the default policy (adaptive tuning
   deferred). Earning, ledger, and treasury are real; **spending and decoration are
    stubbed** — the v1 home shows treasury, basic stats, and a mission CTA without
    a visual or customizable kingdom. No social backend in v1.

## The core insight

The app sits in the **authority position**: it tells a 9-year-old "right" or "wrong"
about 1,200–2,000 times per year (10 exercises × 3–5 missions per week × 40 school
weeks — the KPI floor is 3/week, the design ceiling 5). If 1% of verdicts are
wrong, that is 12–20 moments per year where the app wrongly tells a child they were
wrong — with a parent watching. That is not a defect rate, that is a product-ending
trust failure. Therefore: verified answer keys, deterministic grading, an explicit
acceptance policy per exercise, a dispute pipeline, and the verifier escape rate as
a first-class KPI.

## Positioning

German Grundschule families are already served: ANTON is free and everywhere — but
requires the family to *know* what to train; bettermarks, Sofatutor, and Duden
Learnattack are paid curriculum-aligned content libraries — without diagnosis of
*your* kid's actual work; private tutoring diagnoses, but costs 20–40 EUR/hour.
Knowdom's wedge is **diagnosis from real schoolwork** — no other consumer app does
this — plus training coordinated to the kid's actual class and Lehrplan, and a trust
architecture (verified verdicts, dispute pipeline) that is itself a parent-visible
feature. This sharpens the pilot kill decision: if families churn to ANTON after the
novelty, the differentiator failed, not the loop.

## Personas

**The Parent (operator).** Photographs schoolwork, confirms extraction, and reads a
one-glance progress overview: what the kid currently struggles with, how mastery is
trending, and — when something is not working — a concrete intervention hint (mission
completion dropped off, a topic is not improving despite practice, frustration
patterns, a broken ingestion streak). A weekly digest (F-032) summarizes progress,
points earned, and recommendations — deterministic locale templates in the first
pilot, with optional LLM prose deferred. Time budget: under one minute per session.
Value sought: knows what the kid is weak at without grading anything or nagging
anyone, and knows when to step in without watching every session. The parent is the
bottleneck of the whole loop — the app is dead if photographing dies, so the app
itself signals when the loop is breaking instead of dying silently. Delivery:
reminders via installed-PWA push with email fallback (F-033) — an unprompted app
loses to kitchen-table friction.

**The Kid (learner, 9–10).** Owns the kingdom. Does missions on a shared tablet, logs in
with avatar + PIN. Reads German comfortably at grade level, writes slowly — all answers
are structured (multiple choice, numeric, fraction keypad, unit+value), never free text.
Sees only validated, age-appropriate, i18n'd content; never sees raw LLM output, never
chats with a model.

**Pilot families (3–5).** Same flow, same region, same Bundesland curriculum alignment
preferred. Written parental consent before onboarding.

## Product principles

1. **Verdicts are sacred.** Every exercise a kid sees has a machine-checked answer key;
   grading is exact arithmetic; disputes are cheap to file and expensive to ignore.
2. **Flexible, bounded incentives.** Coins reward effort, verified performance
   (including parent-confirmed test outcomes and improvement deltas), and revisiting
   rusty topics. Reward weights adapt per kid to steer practice where it is needed:
   an LLM proposes policy adjustments, hard bounds and the deterministic ledger
   dispose. Improvement earns more than level (a struggling kid has the most earning
   headroom), and daily caps bound farming; kingdoms must not become status rankings
   of academic performance.
3. **LLM proposes, the deterministic core disposes.** Models extract, classify, draft
   exercises. Scheduling, economy, grading, and state changes are deterministic code.
4. **Piggyback on existing rituals.** Tests already come home for signature; homework
   already exists. The app organizes and grades what already happens instead of
   inventing new obligations.
5. **Privacy is architecture, not a setting.** EXIF stripped, photos deleted after
   extraction + confirmation, EU inference, no trackers, minimal retention of derived
   data.

## Scope

- **Market:** Germany. Dev language English; UI i18n-first with German (`de`) as default
  locale and `en` as the second, so further locales are additive, not a rewrite.
- **MVP subject:** grade-4 mathematics (all answer types deterministically verifiable —
  this was the selection criterion).
- **Ingestion:** Klassenarbeiten (gold signal: teacher's corrections are ground truth),
  homework sheets (weekly cadence), class work / Schulheft pages (accepted, noisiest
  tier — parent confirmation always gates the record).
- **Devices:** parent's phone (photo, dashboards); kid's shared tablet (missions,
  kingdom). Modern mobile browsers, PWA-grade responsiveness, no native apps in v1.
- **Cost posture:** grading, scheduling, and hints never touch a model; images are
  preprocessed client-side and drafting is batched at budget tiers (ADR-008). Marginal
  cost per active kid is cent-level (planning range EUR 0.05–0.30), so a free family
  tier is not economically fatal — pricing keeps headroom.

## Legal and privacy constraints (design inputs, not afterthoughts)

- GDPR-K: parental consent for minors (Germany applies the strict 16 default; consent
  records are a first-class entity, captured at onboarding (F-005)).
- Photographs of schoolwork can contain names, class, teacher names, grades. Therefore:
   EXIF stripped on-device and on ingest, visible identifiers absent from the
   uploaded image, temporary photos and drafts expire one hour after upload
   even if extraction stalls; only derived structured data remains after purge.
- A DPIA-lite is written before the pilot (see [docs/06](06-mvp-scope.md) checklist).
- LLM inference: verified EU-region processing (zero-data-retention alone is
  insufficient), behind a swappable provider port (ADR-002). Supabase EU region
  for the database.
- Share cards carry kingdom names, never real names or photos of children.

## Non-goals for v1 (explicit)

- No social features at all in v1: no friend codes, no visits, no chat — and no
  share-card export pipeline either (visual kingdom presentation and export are
  deferred together with the unstubbed economy).
- No coin spending in v1: earning, ledger, and treasury are real; DecorationShop and
  KingdomEditor are flagged stubs (the reward system is deliberately de-emphasized in
  MVP — see docs/06).
- No free-form kid-facing LLM chat. No free-text answers.
- No second subject (Deutsch is the first candidate for v2 — grammar exercises with
  verifiable answer types).
- No offline mode, no native apps, no school/B2B distribution.
- No multi-Bundesland curriculum packs (one taxonomy aligned to the pilot's Bundesland).
- One kid per family account in v1 (schema supports more).

## v2+ ideas (parked, not promised)

Unstubbed decoration economy (spending, shop, kingdom editor) together with the
adaptive `reward_tuner` policy; Deutsch grammar suite; kingdom map where rusty topics appear as regions that visibly
"rust" and get polished by warm-ups; parent-approved friend-code visits of kingdoms;
sibling kingdoms under one family; printed weekly parent report; multi-Bundesland
taxonomy packs.

## Success metrics

Product KPIs and the pilot plan live in [docs/06-mvp-scope.md](06-mvp-scope.md). The
headline metrics: parent-loop adherence (>= 3 ingestion sessions/week sustained,
with captured/eligible opportunities), kid engagement (>= 3 default missions/week,
with extras and distinct practice days separately), independently labeled
per-tier extraction quality, and verdict correctness (100% of shipped answer
keys). Report verdicts, audit sample size, audit-found and dispute-found escapes
separately; detected escapes are a lower bound, not proof of a 0.1% true rate.
