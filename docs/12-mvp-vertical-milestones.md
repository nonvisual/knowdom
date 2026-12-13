# MVP Vertical Milestones

Status: proposed delivery sequence, **not an execution-ready issue backlog**.
Scope and trust contracts remain in
[docs/02](02-feature-map.md), [docs/05](05-verification-charter.md), and
[docs/06](06-mvp-scope.md). [DEC-005](09-decision-log.md#dec-005--confirmed-schoolwork-before-first-mission)
replaces the generic day-one placement rule: the first practice is based on
parent-confirmed photographed schoolwork.
[DEC-006](09-decision-log.md#dec-006--photo-only-capture-with-staged-on-device-pii-controls)
removes problem entry: M1 uses an unedited photo framed without visible
identifiers, M2 adds optional on-device cropping/masking. With no safe
confirmed photo, the kid sees a waiting state, not generic drills.

## What counts as a milestone

Each checkpoint delivers a runnable frontend, API, worker where needed, and
persistent database. A synthetic parent takes a photograph, confirms a result,
the kid practices **that result's topic**, and the parent sees the linked
outcome. Later checkpoints extend this *same* journey; they never replace it
with a set of disconnected feature demos. Each exit reruns the earlier
journeys, adds automated integration/property/E2E proof for its changes, and
requires an independently driven, synthetic-only Playwright **recording** of
the whole new parent-to-kid-to-parent journey. Link the recording or
repository-accessible workflow artifact with the flow/journey ID, tested head
SHA, and outcome; verify the link opens and contains no personal data. A
trace, screenshots, or unit tests alone do not satisfy the recording gate
([UI evidence policy](05-verification-charter.md#independent-ui-recording)).

These are engineering checkpoints, **not pilot permissions**. No real family
photos enter an application demonstration until the separate consent,
provider-route, privacy, labeling, concurrency, and legal gates in docs/05–06
are satisfied. No kid sees an unverified exercise, unpersisted verdict,
unvalidated model text, or provisional reward at any checkpoint. A fake
extraction provider on synthetic images proves integration, not real-document
accuracy or lawful external inference. If a necessary safety component makes
M1 large, split its implementation into small issues, **not** into a
horizontal milestone or a shortcut around that safety component.

## M1 — One photographed sheet produces the first targeted mission

**Recorded journey:** The synthetic parent onboards, pairs the tablet, takes
an unedited photo of a single-page marked arithmetic sheet already free of
visible identifiers, previews the whole page and confirms it is safe to
upload. If framing is unsuitable, they retake it; M1 has no crop/mask editor.
The extraction job returns a complete, legible, unambiguous draft with one
mapped incorrect item. The parent sees the item/topic, confirms in one
action, and gets a
document-linked receipt with the next unstarted practice date. The kid signs
in with PIN, completes a **one-exercise** mission with a verified numeric
exercise targeting **that confirmed topic**, receives retry/hint/reveal and a persisted
verdict, can report it, earns a bounded committed reward, and returns home.
The parent opens the result linked to the photographed document. Refresh and
re-entry preserve the document, mission, attempts, dispute, and balance.
Before confirmation, the kid sees a waiting state; uploading alone never
creates practice or mastery.

**Named synthetic fixture contract:** `m1-a4-single-error` is one
identifier-free, single-page marked sheet with exactly one legible incorrect
written-addition item (for example `47 + 28 = 65`, marked incorrect), mapped
to the reviewed taxonomy's `A4` topic. The independent key is `75`; the
fake extraction returns one item and no omissions/uncertainty. Its first
mission has exactly one verified `A4` numeric exercise, persisted attempt(s),
and a result linked to this confirmed document. The actual fixture asset,
taxonomy version and immutable expected payload are pinned in the
implementation issue before coding; if the reviewed taxonomy changes the
ID, update this contract by human review rather than silently remapping it.
DEC-007 preserves the one-exercise-per-topic rule; a ~10-minute mission is
the normal target, not a minimum for this one-topic first day.

- **Deliver together:** F-005 onboarding, consent, pairing, moderated kingdom
  name and initial ledger grant; F-001 single-page identifier-free capture,
  parent preview/retake, on-device plus server EXIF removal, deduplication
  and queued extraction; F-002 complete-draft gate, confirmation and linked
  receipt; F-025 versioned reviewed taxonomy; F-027 strict extraction schema, bounded
  retry and EU-only provider boundary (deterministic fake provider for E2E);
  F-026 complete retention/absolute expiry; F-009 full family-scoped
  export/erasure and late-worker exclusion; F-022 confirmed-topic first
  mission; F-020/F-021 verified numeric templates, independent keys and
  exact grading; F-010–F-014 PIN, home, mission, runner and dispute control;
  F-028 frozen-rule replay, remediation/child notice, maintainer path and
  corpus closure; F-024/F-030 ledger/default-policy bounds and daily cap;
  F-015 animation after committed mission reward; F-029 complete `de`/`en`
  keys on shipped routes. No crop/mask editor, problem entry, generic
  placement, photo-free practice, or raw model response is shown. M1 uses
  synthetic sheets only; identifier-free framing is parent-confirmed, not
  automatically verified by the app.
- **Exit proof:** `knowdom check` (<30s),
  `knowdom verify-exercise --suite all`, `knowdom tlc` (ArtifactPipeline +
  EconomyLedger), and an automated photo -> receipt -> targeted practice ->
  linked result browser flow with its required recording.
  Exercise/verdict/dispute properties, injection
  corpus and remediation, PIN lockout and auth/family isolation, idempotent
  starts/submits/grants, no unconfirmed gap, duplicate/EXIF/received-byte
  handling, seven-day stalled expiry, 24-hour purge and erasure racing a
  running job have executable tests. Demonstrate the waiting state and
  retake before upload when a synthetic identifier appears. The complete
  `--flow F-001` (including incomplete drafts and crop/mask) exits M2.

**M1 implementation handoff (ordered issue-sized slices, not tickets yet):**

1. Establish the reviewed taxonomy subset, `m1-a4-single-error` fixture,
   typed photo/document/draft/receipt/mission/attempt/ledger contracts and
   deterministic fake extraction output. Prove schema, topic and fixture
   consistency without claiming a runnable user journey.
2. Deliver parent auth/consent, identifier-free capture/preview/retake,
   on-device and server EXIF removal, temporary upload, extraction worker,
   idempotency, expiry, erasure and family isolation. Verify synthetic upload,
   duplicate and erasure races against the contracts from slice 1.
3. Deliver complete-draft review, parent confirmation, gap/receipt persistence
   and rejection/retake paths. Verify no unconfirmed mission or mastery and
   that a discarded artifact has no confirmation receipt.
4. Deliver the verified single-topic exercise, one-exercise scheduler, kid
   PIN/waiting state, runner, verdict/retry/dispute and bounded committed
   reward. Verify deterministic core and persistence independently.
5. Connect parent result to the confirmed document; run the integrated
   browser journey, properties, exercise/TLC gates and independently recorded
   UI journey for the M1 **checkpoint**, not for each preceding slice.

Before creating implementation issues, pin API/data contracts and fixture
bytes, choose issue boundaries with the issue planner under docs/11, and
map each issue to its own focused proof. Do not mark the milestone complete
from isolated slice tests or waive its integrated exit gate.

## M2 — Realistic schoolwork still produces trustworthy practice

**Recorded journey:** A synthetic multi-page marked worksheet has a visible
identifier, both correct and incorrect items, partial credit, and one
ambiguous/missing extraction item. The parent previews the original locally,
crops or masks the identifier **on-device**, compares the original with the
**final preprocessed upload image** after resize/contrast, and confirms all
relevant problems and marks are still legible. If cropping hides a problem,
they reject that crop, adjust it or retake before upload. Only the approved
final version is uploaded. The parent cannot one-click confirm the incomplete
draft; they discard that attempt and retake a **new photo** with different
image bytes (or discard without replacement), correct an existing extracted
mark/topic if necessary, then confirm one complete new document. The
receipt lists the confirmed topics. The kid practices the resulting topics
using all four structured answer types and vetted word-problem templates;
the parent sees a linked result. If no legible identifier-free image can be
made, the upload stops; there is no request to type problems. Parent
password and locked kid PIN recovery are also demonstrable without losing
the photo-linked history.

- **Finish:** F-001 optional on-device crop/mask, original-versus-final
  preview/completeness approval and final-byte-only
  transfer; F-002 multi-page completeness, extracted-field correction and
  new-photo retake path, partial credit and correct-item mastery signal;
  F-008 both recovery paths;
  F-013 MCQ/numeric/fraction/value+unit inputs and latency; F-020/F-021
  verified parameterized drills and vetted word-problem templates across
  the reviewed taxonomy, acceptance modes, readability/near-miss/unit and
  Zahlenraum checks. Broaden F-022 topic selection without changing a
  started mission. M1 privacy, erasure, dispute, and reward guarantees apply
  to every additional item and answer type.
- **Exit proof:** Full `knowdom e2e --flow F-001` including incomplete-draft
  retake/new artifact, duplicate-hash no-op, local crop/mask and a parent-
  rejected crop hiding an item, plus prior journeys and a recording of this
  multi-page-to-linked-result path. Run `knowdom check`, exercise suite and
  both TLC specs. PBT-002's 1,000 sampled cases, human-reviewed template
  golden cases, PBT-003–007/011/017, family scoping and recovery tests cover
  missing items, partial credit, acceptance policies and all answer formats.
  Verify that the original with visible identifiers is never transmitted,
  stored or sent to inference; the discarded attempt has no receipt, and
  the confirmed new document alone links to the result. No inferred
  omissions silently become confirmed gaps.

## M3 — Photos drive safe practice across days and extra missions

**Recorded journey:** The same synthetic family confirms another sheet after
the kid has already started today's mission. That mission stays stable; the
new gap appears in the next unstarted practice. On subsequent Berlin-local
days, rusty and prerequisite topics resurface. The kid finishes a default
mission, chooses an optional extra, re-enters it, sees the committed reward
and school-day streak; the parent sees the document-linked progress. A
disputed verdict is replayed against its frozen acceptance rule and either
remediated with a corpus regression or routed to a maintainer, never the
parent.

- **Finish:** F-012 default/extra concurrency, midnight expiry, idempotent
  resume/submit and shared cap; F-022 FSRS, overdueness/backlog, topic caps
  and same-day extra non-advancement; F-023 deterministic prerequisite DAG;
  F-011 streak/progress; F-015 school-day/vacation/illness streak rewards;
  F-030 full default-policy incentive weights and bounds; F-028 regression
  and child-notice behavior under repeat use. Keep F-016/F-017 spending
  disabled.
- **Exit proof:** Full `knowdom e2e --flow F-012`, `--flow F-014`,
  `--flow F-024` and previous photo journey, plus a recorded multi-day
  photo-to-practice-to-parent-result journey. `knowdom check`, exercise
  suite and both TLC specs pass. Against **Postgres**, not SQLite alone,
  test concurrent starts, retry submissions, atomic daily earn cap,
  Berlin-midnight late submissions, same-day FSRS rules, dispute ledger
  remediation and erasure racing extraction (PBT-008/009/014/018/019/023/024).

## M4 — The photographed-schoolwork loop is pilot-ready

**Recorded journey:** Across synthetic weeks, the parent photographs new
schoolwork, confirms it, and sees the kid's targeted results. Data-backed
intervention signals explain what needs attention; an opted-in weekly nudge
prompts the next photograph and after-school reminders prompt practice via
the available push/email channels. A deterministic weekly digest summarizes
the photo-to-practice history, separate default/extra completions, distinct
practice days, weak topics and points. The parent can export and erase the
family; the kid still completes verified, rewarded missions.

- **Finish:** F-027 verified actual EU provider processing route (no real
  photos before pilot authorization); F-007 versioned signals/actions; F-032 deterministic
  locale-complete digest over a stored snapshot; F-033 channel preferences,
  PWA push/email fallback, delivery idempotency, weekly photo nudge and
  after-school reminder; F-005 install guidance; F-001 eligible-opportunity
  reporting; F-009/F-026 retained export/erasure/expiry evidence; F-029
  route parity. F-016/F-017 ship only as flagged placeholders with disabled
  spending. No deferred LLM prose/drafting/reflection, dashboards, shop
  behavior or share-card export.
- **Exit proof:** Rerun **all five** golden flows from docs/02 and M1–M3
  journeys with `knowdom check`, exercise suite and both TLC specs. Record
  the multi-week photo -> mission -> parent digest/signals journey.
  Test thresholds, locale templates, notification scheduling/preferences/
  fallback and full export/erasure. Before real families enter the pilot,
  independently review every legal checklist and pilot evidence gate in
  docs/05–06: consent, DPIA-lite, verified EU processing route and
  redaction, real-document whole-page labeling and denominators, retention,
  erasure/concurrency on Postgres, and the full linked outcome. Synthetic
  recordings alone do not satisfy these real-world gates.

## MVP feature allocation and evidence levels

**M1 slice** means implemented and tested for the synthetic first-photo
journey, **not** full MVP acceptance for every feature it touches. **Full
MVP by** means the docs/02 and docs/06 acceptance criteria have checkpoint
proof; a later checkpoint may extend an already implemented slice. **Pilot
gate** means separately reviewed permission to process real family photos,
including actual EU provider route, consent and privacy evidence. No
synthetic-only checkpoint or fake provider satisfies that gate.

| Full MVP by | Feature IDs | Earlier slice / completion boundary |
| --- | --- | --- |
| M1 | F-014, F-025, F-026, F-028 | First-photo verdict/dispute, reviewed taxonomy and retention gates work with synthetic evidence. |
| M2 | F-002, F-008, F-010, F-013, F-020, F-021 | M1's review, PIN and numeric template slice expands to incomplete/multi-page review, recovery, answer types and vetted templates. |
| M3 | F-009, F-011, F-012, F-015, F-022, F-023, F-024, F-030 | M1 implements erasure, ledger/cap and targeted mission; M3 proves Postgres extraction/erasure races, concurrent starts, retry submissions and the shared atomic cap across extra missions. |
| M4 | F-001, F-005, F-007, F-027, F-029, F-032, F-033 | M1 implements identifier-free capture, consent, strict model schema/port and keys on shipped routes; M2 adds crop/mask; M4 completes opportunity reporting, install guidance, route parity, EU provider-route evidence, signals, digest and reminders. |
| Stubbed at M4 | F-016, F-017 | Placeholder only; no spending or editor behavior. |

F-027's M1 fake-provider/schema proof is **synthetic implementation**, not
EU processing proof; M4 must document the verified actual route before
real-photo pilot authorization. F-024's M1 ledger proof is not the M3
Postgres cross-mission atomic-cap proof. The pilot gate remains separate
even after full MVP acceptance. This accounts for every **MVP** and **Stub**
ID in docs/02. Its **Later**
IDs (F-003/F-004/F-006/F-018/F-031/F-042/F-044/F-045) remain outside
the milestones. Each future issue should name its F-IDs, the photo-to-result
journey it advances, and criterion-to-proof mapping; follow
[docs/11](11-autonomous-development.md) for issue planning and review.
