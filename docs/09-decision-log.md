# Decision Log

This log records human decisions that materially shape Knowdom. Agents may research
options and recommend a course, but an authorized human maintainer makes the decision.
See [AGENTS.md](../AGENTS.md#human-owned-decisions).

## Entry format

Use sequential IDs (`DEC-001`, `DEC-002`, ...). Add a new entry for every decisive
product, architecture, scope, safety/privacy/legal, security, verification,
grading/economy, or otherwise high-impact decision. Record it before implementation.
For reversals or material changes, add a new entry and identify the entry it supersedes.

Each entry must include:

- **Date** — when the human decision was made (`YYYY-MM-DD`).
- **Decision owner** — the authorized human who decided.
- **Context** — the problem, constraints, and why a decision is needed.
- **Options considered** — meaningful alternatives, including deferral when relevant.
- **Decision** — the chosen option, stated unambiguously.
- **Rationale** — why it was chosen.
- **Consequences** — tradeoffs, risks, follow-up work, and conditions for revisiting.
- **References** — related issue, PR, spec, or documentation.

## Decisions

### DEC-001 — Read-only PR review agent

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner)
- **Context:** PR review needs to verify that changes solve the stated problem, are
  supported by evidence, and respect the repository's safety and verification contracts.
  Reviewers must not silently modify the code they are evaluating.
- **Options considered:** Keep review guidance informal in the general agent
  instructions; or define a dedicated, permission-restricted reviewer and a durable
  review contract.
- **Decision:** Use a dedicated read-only reviewer, defaulting to the low-cost
  `openai/gpt-6-luna` model. It must compare implementation to the issue/PR intent,
  require feasible proof, inspect relevant risk boundaries, and publish its structured
  verdict and all findings as a PR comment. It may read, search, run approved
  verification commands, and post that comment; it may not edit source, commit, push,
  merge, or otherwise change the reviewed code. Any PR adding or materially changing a
  decision-log entry requires human review before merge.
- **Rationale:** Review should independently test intent and evidence without polluting
  the diff or bypassing accountability. A narrow, affordable reviewer enables this
  process to run consistently.
- **Consequences:** Functional changes without feasible automated proof are blockers.
  Auth/authz, payments, migrations, CI/CD secrets, changes exceeding 800 lines,
  cross-module refactors of 300–800 lines, new cross-cutting patterns, and decision-log
  changes require human review. Review configuration and comment format live in
  [docs/10-pr-review-agent.md](10-pr-review-agent.md).
- **References:** [PR #3](https://github.com/nonvisual/knowdom/pull/3), this review-policy
  change.

### DEC-002 — Simplify MVP scope and allow extra missions

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner)
- **Context:** Parent review is too slow; insights, triage, and kingdom visuals overburden
  MVP; one mission per day limits voluntary practice.
- **Options considered:** Keep the original scope or simplify MVP and defer advanced features.
- **Decision:** F-002 gets one-action confirmation with optional corrections; F-003
  and F-006 move to Later. F-014/F-028 retain deterministic dispute resolution and
  maintainer review. F-011 shows treasury and basic stats, no kingdom visuals or
  customization. F-012 permits optional extra bounded missions.
- **Rationale:** Cut friction and complexity without losing verdict safeguards.
- **Consequences:** Extra missions require distinct IDs and share the daily earn cap;
  unresolved disputes go to maintainers. Supersedes D-20's v1 visual-kingdom assumption.
- **References:** [Feature map](02-feature-map.md), [statecharts](04-statecharts.md),
  [MVP scope](06-mvp-scope.md), [PR #6](https://github.com/nonvisual/knowdom/pull/6).

### DEC-003 — Pilot-readiness contracts for capture, practice, grading, and privacy

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; confirmed in issue #7 implementation discussion).
- **Context:** The simplified MVP in DEC-002 leaves ambiguous the reliability of
  one-action confirmation, extra-mission scheduling, dispute acceptance, photo
  handling, and which model features the first pilot actually needs.
- **Options considered:** Keep permissive equivalence for automatic dispute
  overturns or preserve the frozen exercise rule; update FSRS for every same-day
  attempt or reserve stability changes for distinct days; carry unfinished extras
  across midnight or close them at the day boundary; accept EU residency *or*
  zero-data-retention contracts or require EU-region inference; send sheets with
  visible identifiers to a provider or redact before transfer/manual-entry
  fallback; retain LLM digest prose, drill drafting, and reflection in the first
  pilot or defer each pending evidence.
- **Decision:** Re-adjudicate only against the frozen exercise and acceptance rule;
  suspected wording or policy defects go to a maintainer. Same-day extra-mission
  attempts do not advance FSRS; unfinished extras close at the Europe/Berlin day
  boundary and late submissions are rejected. Require EU-region inference and
  removal of visible identifiers before provider processing (otherwise manual
  entry); photo bytes have an absolute seven-day expiry from upload, including
  stalled jobs. The first pilot uses deterministic weekly summaries and verified
  templates; LLM digest prose, drill drafting, and practice reflection are deferred
  pending separate evidence.
- **Rationale:** Honor the original grading promise, prevent repeat farming and
  ambiguous midnight rewards, avoid sending kid identifiers to external inference,
  bound exposure under worker failure, and test the schoolwork-to-practice loop
  without optional model-dependent features.
- **Consequences:** Align ADR-002, ADR-004, acceptance criteria, statecharts, and
  PBT-018. Explicit Postgres concurrency, erasure-race, and real-document quality
  evidence remain pilot gates, not claims of completed verification. Supersedes
  ADR-002's EU-or-ZDR provider criterion, docs/03's permissive dispute rule, and
  the initial-pilot assumptions for F-031/F-032 and LLM drill drafts; later
  expansion requires a new decision.
- **References:** [Issue #7](https://github.com/nonvisual/knowdom/issues/7),
  [system design](03-system-design.md), [MVP scope](06-mvp-scope.md),
  [verification charter](05-verification-charter.md).

### DEC-004 — Sequential autonomous issue workflow with risk-gated merging

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner)
- **Context:** The project wants agents to implement issues with less routine intervention
  while ensuring the coding agent is not the sole judge of correctness. Existing checks,
  review guidance, and merge tiers need a clear issue-to-PR procedure and role boundaries.
- **Options considered:** Keep the existing rules without a per-issue process; delegate
  planning, implementation, and review to separate agents for every task; or use a
  read-only planner when scoping, the primary coding agent as implementer, deterministic
  gates, and an independent read-only reviewer. Begin sequentially or parallelize broadly.
- **Decision:** Establish a progressive-disclosure issue workflow in
  [docs/11-autonomous-development.md](11-autonomous-development.md), linked concisely from
  `AGENTS.md`. Add a read-only issue planner; use the primary coding agent as implementer
  and the existing reviewer as independent judge. Work sequentially by default; parallel
  work requires stable interfaces and independently verifiable tasks. Preserve the
  existing risk tiers: Tier 1 may auto-merge only when deterministic checks, proof, and a
  current independent reviewer approval are enforced as required merge conditions. Tier
  2 and Tier 3 remain subject to human review/approval as already specified. A review
  comment alone is not a required status check; do not represent auto-merge as active
  until branch protections and CI integration enforce the policy.
- **Rationale:** Role separation limits self-review without multiplying agents
  unnecessarily. Sequential work keeps failures attributable while the process and
  interfaces mature. Progressive disclosure makes the workflow discoverable without
  loading its full details into unrelated tasks. Deterministic enforcement, not agent
  assurances, is the safety boundary for automatic merging.
- **Consequences:** Issue planning, implementation, proof, review, and merge eligibility
  now have explicit steps and stop conditions. A later infrastructure change is needed
  to make Tier 1 auto-merge operational; any such enforcement change must itself be
  reviewed as high-risk. Parallelism may be introduced only when its prerequisites are
  met. This decision does not authorize agents to make other human-owned product or
  trust decisions.
- **References:** [Autonomous development workflow](11-autonomous-development.md),
  [verification charter](05-verification-charter.md), [PR review contract](10-pr-review-agent.md).

### DEC-005 — Confirmed schoolwork before the first mission

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; explicitly chose the
  photo-first option in the MVP milestone discussion).
- **Context:** The generic day-one placement rule allowed practice with no
  schoolwork context. The first experience should demonstrate Knowdom's
  differentiator: practice customized to the kid's actual schoolwork.
- **Options considered:** Keep generic placement as the default; prefer a
  photo but offer placement when no schoolwork is available; or require
  parent-confirmed schoolwork before the first mission, with manual entry
  only when safe photo upload/extraction cannot work.
- **Decision:** Onboarding starts with a schoolwork photo. After local
  identifier masking and whole-page preview, the parent uploads for
  extraction, reviews and confirms the result; only then can the kid
  start the first mission, targeted to confirmed topics. If safe upload
  or extraction cannot work, the parent manually enters that schoolwork
  and confirms it instead. Without confirmed schoolwork, the kid sees
  a waiting state and cannot start a generic placement mission. Remove
  the day-one placement path; retain later gapless mixed review *after*
  the first confirmed artifact.
- **Rationale:** An immediate generic drill does not test the photo-to-
  personalized-practice promise. The waiting state is an explicit
  tradeoff rather than presenting unrelated practice as custom.
- **Consequences:** Supersedes the day-one placement choice in D-02 of
  [docs/08](08-open-decisions.md) and the related cold-start contract
  in docs/02–06. Onboarding must guide capture and safely fall back to
  manual entry for the same schoolwork; families with no schoolwork
  available cannot start practicing yet. Verification must assert no
  mission or artifact-derived mastery before parent confirmation.
  The vertical MVP sequence starts with a photographed full loop.
- **References:** [PR #10](https://github.com/nonvisual/knowdom/pull/10),
  [feature map](02-feature-map.md), [statecharts](04-statecharts.md),
  [MVP scope](06-mvp-scope.md), [vertical milestones](12-mvp-vertical-milestones.md).

### DEC-006 — Photo-only capture with staged on-device PII controls

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; clarified the M1/M2 capture
  flow in the MVP milestone discussion).
- **Context:** Typing worksheet problems is too much parent friction. A
  parent should take a photo; deleting it after extraction does not make
  sending visible identifiers to a provider acceptable. Photo retention
  may be temporary during extraction and review, not permanent.
- **Options considered:** Parent manually enters problems when masking is
  hard; ship crop/mask editing in the first milestone; or start with an
  identifier-free, unedited photo and add local crop/mask editing in M2.
  Store no image bytes at all, or allow bounded temporary storage.
- **Decision:** M1 requires a photo taken with visible identifiers outside
  the frame, previewed and confirmed by the parent before upload; it has
  no crop/mask editing and no problem-entry fallback. If the photo is
  unsuitable, retake it; if no safe photo can be taken, do not upload or
  start the first mission. M2 adds optional on-device cropping/masking
  **before any image upload**; only the processed image can leave the
  device. Parent review may correct extracted fields, but never requires
  typing missing problems: retake/reprocess or discard an incomplete
  extraction. Strip EXIF on-device before transfer and again server-side.
  Temporary server-side photo storage is permitted under F-026's existing
  deletion deadlines; no permanent photo archive.
- **Rationale:** Preserve the photographed, personalized loop while
  minimizing parent work and never relying on deletion *after* provider
  transfer as a substitute for pre-upload PII removal.
- **Consequences:** Supersedes DEC-005's manual-entry fallback, DEC-003's
  manual-entry fallback, and historical D-15's fallback only; their
  photo-first confirmation and EU-region/retention safeguards remain.
  M1 demos use synthetic, already identifier-free sheets. M2 tests that
  unprocessed originals never reach storage, logs, or inference. Real
  documents still require consent, parent preview, and verified EU
  processing; unsafely framed sheets cannot enter the pipeline.
- **References:** [PR #10](https://github.com/nonvisual/knowdom/pull/10),
  [feature map](02-feature-map.md), [MVP scope](06-mvp-scope.md),
  [milestones](12-mvp-vertical-milestones.md).

### DEC-007 — One-exercise first mission for one confirmed topic

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; chose the short one-exercise
  M1 mission in response to the milestone contract review).
- **Context:** The M1 fixture has one confirmed incorrect topic, while the
  mission contract permits a topic only once per mission. Several exercises
  on that same topic would violate the documented uniqueness invariant.
- **Options considered:** A short one-exercise first mission; several
  exercises on the same topic with a revised uniqueness rule; or a fixture
  with multiple distinct confirmed topics.
- **Decision:** Preserve one exercise per topic per mission. The M1 first
  mission may have exactly one verified exercise targeting the sole confirmed
  incorrect topic. The workload limit is a maximum, not a minimum; later
  missions may contain more exercises when more distinct eligible topics
  exist. Do not pad the first mission with unrelated placement exercises.
- **Rationale:** Keep the first mission grounded in confirmed schoolwork
  without silently weakening the scheduling invariant or inventing topics
  the parent did not confirm.
- **Consequences:** M1's synthetic fixture and E2E proof must assert the
  single topic/exercise, persisted verdict and linked parent result. Describe
  the shorter first mission honestly; the default ~10-minute duration is a
  general target, not a minimum for this one-topic cold start.
- **References:** [PR #10](https://github.com/nonvisual/knowdom/pull/10),
  [mission statechart](04-statecharts.md),
  [vertical milestones](12-mvp-vertical-milestones.md).

### DEC-008 — Full-length practice from a single confirmed topic

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; corrected the M1 mission
  contract in the milestone discussion).
- **Context:** DEC-007 interpreted “unique topics” as one exercise per topic
  and reduced a first mission based on one photographed error to one question.
  That is not the intended training experience.
- **Options considered:** Keep DEC-007's one-exercise mission; require a
  photograph with many different errors; or generate several distinct,
  verified practice exercises for each confirmed topic.
- **Decision:** Supersede DEC-007. The default mission has 10–12 exercises.
  When the first confirmed photo has one exercise mapped to one topic,
  assemble **12 distinct, verified practice exercises** on that topic,
  whether the photographed answer was right or wrong.
  “Unique topics” means each topic occupies one mission block, **not** that
  each topic can supply only one exercise. Exercise instances, answers and
  attempts stay distinct; do not repeat the photographed item verbatim or
  pad with unrelated placement topics. M1 instantiates parameterized,
  verifier-checked templates; LLM exercise drafting remains deferred under
  DEC-003. Same-topic attempts do not create multiple same-day FSRS advances
  or duplicate ledger grants.
- **Rationale:** The photo identifies the learning need; the mission gives
  enough varied practice to train it.
- **Consequences:** Replace the M1 single-exercise fixture expectation with
  12 related exercise instances and adjust scheduler, statechart, PBT and
  E2E contracts. Other default missions keep the 10–12 exercise range and
  <=12 cap. DEC-007 remains as history, not the current rule.
- **References:** [PR #10](https://github.com/nonvisual/knowdom/pull/10),
  [mission statechart](04-statecharts.md),
  [vertical milestones](12-mvp-vertical-milestones.md).

### DEC-009 — OpenAI extraction provider for M1, selected by configuration

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; specified the initial API
  provider and model-agnostic code in the milestone discussion).
- **Context:** M1 needs actual photographed-schoolwork extraction, while
  deterministic integration tests need a fake provider. The provider and
  model may change after the MVP.
- **Options considered:** Hardcode a model SDK throughout the application;
  use only a fake provider; or select an OpenAI API extraction adapter
  through the existing `ModelProvider` port and configuration.
- **Decision:** M1 integrates the OpenAI API for `vision_extractor` through
  `backend/app/services/llm/`, with provider selection, model identifier and
  credentials supplied by configuration. The application, schemas and
  deterministic core depend on the provider port, not an OpenAI SDK or
  model-specific response format. Retain the deterministic fake adapter for
  repeatable E2E tests. A different provider needs a compatible adapter;
  changing a configured model still requires schema, quality and safety
  verification. This decision does not enable LLM exercise drafting.
- **Rationale:** Start with the requested API without binding product
  behavior or verification to one model.
- **Consequences:** Before sending **any** schoolwork image to the live API,
  verify the configured OpenAI processing route meets ADR-002's EU-region
  requirement; do not infer EU residency from the provider name or a
  retention setting. M1 must prove the live adapter with an identifier-free
  **synthetic** sheet after route verification; if that route cannot be
  verified, live inference and M1 provider acceptance are blocked rather
  than silently substituting another service. The independent, locally
  runnable E2E uses the fake adapter without credentials. Parent-approved
  images and F-026 deletion remain mandatory; real-family use also
  requires the separate pilot gates.
- **References:** [PR #10](https://github.com/nonvisual/knowdom/pull/10),
  [ADR-002](03-system-design.md#adr-002--llm-boundary-one-module-provider-port-eu-inference),
  [MVP scope](06-mvp-scope.md), [vertical milestones](12-mvp-vertical-milestones.md).

### DEC-010 — Locally runnable M1 with local-only email delivery

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; made local runnability
  an M1 gate and allowed a simplified email flow).
- **Context:** The first integrated checkpoint must be demonstrable on a
  developer machine. External email delivery and an unverified live photo
  inference route must not block a synthetic local journey.
- **Options considered:** Require external email and live model credentials
  for local startup; bypass auth verification; or use configured local
  adapters while preserving real application auth transitions.
- **Decision:** M1 must start locally with documented commands through the
  `knowdom` CLI and run its complete synthetic parent-photo-to-kid-to-parent
  journey against local services and persistent Postgres. Select the
  deterministic fake extraction provider locally by configuration; keep the
  OpenAI API adapter for permitted live extraction. For auth-related email
  in local development, use a local mail sink/inbox (or equivalently
  inspectable local delivery adapter), with no external email service
  required. The actual token creation, expiry, consumption, authorization,
  PIN and family isolation paths still execute; do not hardcode a bypass or
  send real-family mail through the local adapter. External delivery may be
  added when the relevant channel/recovery flow needs it.
- **Rationale:** Local end-to-end proof should exercise the real app
  boundaries without depending on external provider accounts or weakening
  production auth.
- **Consequences:** M1 exit includes a clean local start, seeded synthetic
  fixture, email retrieval if the auth flow uses email, restart/re-entry
  persistence, full linked result, `knowdom` gates and independent UI
  recording. Document the adapter/config split and ensure the local
  mail sink cannot be selected in a real-family deployment.
- **References:** [PR #10](https://github.com/nonvisual/knowdom/pull/10),
  [vertical milestones](12-mvp-vertical-milestones.md),
   [MVP scope](06-mvp-scope.md).

### DEC-011 — CI executes tests independently of lint, and reviewers verify execution

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project maintainer).
- **Context:** The bootstrap fast gate can fail before reaching tests. A green lint
  run or a test file in the diff does not establish that tests ran on the PR head.
- **Options considered:** Keep tests only in the fail-fast check; or also run the
  available suites in an independent CI job and verify their execution in review.
- **Decision and rationale:** CI runs the available test suites on every PR, even
  when lint or audit fails. The reviewer checks that tests cover changed behavior,
  verifies that they executed on the reviewed SHA, and explicitly questions missing
  or skipped evidence. Independent execution keeps a lint failure from hiding test
  failures.
- **Consequences:** CI reports test outcomes separately. Missing feasible tests or
  missing proof of their execution remains a review blocker. Feature suites are added
  as they become available; their absence is reported rather than silently treated as
  a pass.
- **References:** [#20](https://github.com/nonvisual/knowdom/issues/20),
  [#22](https://github.com/nonvisual/knowdom/issues/22),
  [PR #48](https://github.com/nonvisual/knowdom/pull/48),
  [review contract](10-pr-review-agent.md).

### DEC-012 — Include screenshots with UI recordings

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project maintainer).
- **Context:** A recording shows the flow, but a reviewer must scrub it to inspect
  an individual screen or state.
- **Options considered:** Keep recording-only evidence or include still screenshots
  of the changed feature alongside the recording.
- **Decision and rationale:** Require both for UI changes. A screenshot from the
  same verified flow gives reviewers a stable view of the result, while the
  recording shows how the user got there.
- **Consequences:** Publish both artifacts for the tested commit and have the
  reviewer check that they open and show the changed feature using synthetic data.
- **References:** [PR #51](https://github.com/nonvisual/knowdom/pull/51),
  [verification charter](05-verification-charter.md#independent-ui-recording).

### DEC-013 — Brandenburg for MVP, with future parent curriculum selection

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project maintainer).
- **Context:** The first photographed worksheet needs one state curriculum and
  one stable topic mapping. Later families may follow a different Bundesland.
- **Options considered:** Hardcode Brandenburg permanently, let parents choose
  during the MVP, or use Brandenburg for the MVP and allow future selection.
- **Decision:** Use Brandenburg for the MVP and reuse the worksheet from PR
  #17. Preserve the ability for a parent to select a different supported
  curriculum in a future release.
- **Rationale:** One curriculum makes the MVP handoff reproducible without
  making the choice permanent for every family.
- **Consequences:** Configure Brandenburg for the MVP. Keep the curriculum and
  version with topic-bearing records so a later selection applies to new work
  without rewriting existing records. M1 uses only written addition (`A4`) and
  its prerequisites from the broader Brandenburg crosswalk. The exact data and
  fixture revision require maintainer review before dependent work uses them.
- **References:** [#18](https://github.com/nonvisual/knowdom/issues/18),
  [PR #17](https://github.com/nonvisual/knowdom/pull/17),
  [M1 contracts](14-m1-first-photo-contracts.md).

### DEC-014 — Accept the exact M1.01 handoff

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project maintainer).
- **Context:** DEC-013 chose Brandenburg, pending review of the exact fixture,
  taxonomy subset, and boundary contracts for downstream implementation.
- **Options considered:** Accept the pinned revision or keep the handoff pending
  for revisions.
- **Decision and rationale:** Accept the exact revision merged in PR #55. It
  fixes a reproducible synthetic worksheet and contract, including
  `DE-BB / taxonomy/v0.1 / A4` with prerequisite definitions `A1` and `A3`.
- **Consequences:** Dependent work links to those immutable pins before coding.
  Changes to the worksheet, expected payload, or `A4` require a reviewed revision.
- **References:** [PR #55](https://github.com/nonvisual/knowdom/pull/55),
  [acceptance and immutable pins](https://github.com/nonvisual/knowdom/issues/18#issuecomment-7675696702),
  [#26 handoff](https://github.com/nonvisual/knowdom/issues/26#issuecomment-7675700290).

### DEC-015 — Parent session policy for M1 local authentication

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (maintainer; approved in the #27 implementation conversation).
- **Context:** ADR-007 specifies parent email/password, short-lived JWTs and refresh.
  #27 needs concrete lifetime, revocation, and local provisioning rules.
- **Options considered:** A fixed or sliding session lifetime; reusable or single-use
  refresh credentials; local account provisioning or an email delivery flow.
- **Decision:** Use 15-minute access JWTs and single-use refresh tokens with a fixed
  seven-day stored session lifetime. Logout or replay of a consumed refresh token
  revokes that session. Return `401` for missing or invalid credentials, `403` for
  a valid principal of the wrong role, and the same `404` for another family's
  resource as for an absent one. Provision synthetic parent accounts locally.
  Email is a sign-in identifier; this flow sends no mail.
- **Rationale:** Exercise the actual authentication and family boundaries without
  external credentials or a sign-in bypass. Bound sessions and reject replay.
- **Consequences:** No local mail sink is needed for #27. Recovery, mail delivery,
  kid PIN and pairing remain separate. The change requires Tier 3 human review.
- **References:** [#27](https://github.com/nonvisual/knowdom/issues/27),
  [ADR-007](03-system-design.md#adr-007--auth-parent-jwt-kid-pin),
  [M1 contracts](14-m1-first-photo-contracts.md).

### DEC-016 — Initial M1 mission rewards and daily cap

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner, in the #28 implementation discussion).
- **Context:** The approved M1 contract requires a daily reward cap but does not
  assign production values. The finite TLC amounts are synthetic.
- **Options considered:** A cap exhausted by the first mission, or reserve
  earning headroom for later missions. Round fractional coins down or half up.
- **Decision:** Per kid and Europe/Berlin day, the first mission has a 10-coin
  base and later missions have a 5-coin base. Award a 50% bonus for no mistakes,
  10% for one mistake, and no bonus otherwise. Round half up to whole coins.
  Cap mission earnings at 40 coins per day and award the remaining amount
  if a full reward would cross the cap. The existing one-time 100-coin starter
  grant counts as earnings but does not use this cap.
- **Rationale:** Leave an incentive for additional practice and distinguish a
  one-mistake result from multiple mistakes even on a later mission.
- **Consequences:** This is the initial policy; review it later. The ledger can
  price a later mission without introducing extra-mission scheduling or UI in M1.
  Compensation does not reopen daily earning headroom; spending stays disabled.
- **References:** [#28](https://github.com/nonvisual/knowdom/issues/28),
  [ADR-009](03-system-design.md#adr-009--flexible-bounded-reward-policy-replaces-the-effort-only-economy).

### DEC-017 — Synthetic-only onboarding consent and kingdom names

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (maintainer; approved in the #29 implementation conversation).
- **Context:** F-005 needs concrete, reviewable consent and moderation rules to create a
  child profile and grant its starter coins.
- **Options considered:** Approved names only or moderated free text; synthetic-only
  consent or consent for real families; re-sign in after refresh or restore the short-lived
  access token from tab storage.
- **Decision:** Enable #29 only through explicit local-test flags. Require an unchecked
  version 1 checkbox with the wording below. Persist the consent version, time and checkbox
  method. Allow only `amber-castle` (Bernsteinburg / Amber Castle), `cloudwood` (Wolkenwald /
  Cloudwood), and `silver-grove` (Silberhain / Silver Grove); cap option IDs at 24 characters.
  Keep the existing 15-minute access token in tab session storage; discard the refresh token
  and require sign-in again after access expires.
  - **DE:** Ich bestätige, dass ich dieses Kinderprofil einrichten darf, und stimme der
    Verwendung synthetischer Schuldaten für diesen Test zu.
  - **EN:** I confirm that I am authorized to set up this child profile and agree to the
    use of synthetic schoolwork data for this test.
- **Rationale:** Prove consent, name validation and refresh persistence with synthetic data,
  without relying on a free-text blocklist or storing long-lived credentials in the browser.
- **Consequences:** No real-family consent, or free-text names and blocklist, until separately
  approved. This supersedes the free-text moderation design for the synthetic M1 slice only.
  The change requires Tier 3 human review.
- **References:** [#29](https://github.com/nonvisual/knowdom/issues/29),
  [F-005](02-feature-map.md), [DEC-015](#dec-015--parent-session-policy-for-m1-local-authentication).

### DEC-018 — Remember the tablet; lock the child session

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, in the #30 implementation discussion).
- **Context:** A child on a shared home tablet needs to practice independently
  for more than 15 minutes and return the next day without a parent.
- **Options considered:** A fixed 15-minute session, persistent unlocked sign-in,
  or a remembered tablet with a separate PIN-locked session.
- **Decision and rationale:** Adopt the remembered-tablet model with a four-digit
  PIN, a short-lived single-use pairing code, and a 15-minute inactivity lock.
  Active practice can continue beyond 15 minutes. Explicit lock ends the child
  session; signing in again does not reset practice. The tablet stays paired
  across visits. A parent must be able to remove a tablet before real-family use.
- **M1 parameters:** Keep this slice synthetic-only and PIN setup one-time. A new
  pairing code replaces the previous unused code and expires after 10 minutes.
  The tablet credential can only unlock using the PIN; its 30-day expiry rolls
  forward on successful unlock. Child sessions have a 60-minute overall limit.
  The fifth wrong PIN starts a 30-second per-child cooldown across paired tablets,
  doubling after each further failure up to 15 minutes. An accepted PIN resets
  the failure count.
- **Consequences:** Parent and child access remain separate. PIN recovery,
  device management for real families, and practice UI are follow-on work.
  Tier 3 human review is required.
- **References:** [#30](https://github.com/nonvisual/knowdom/issues/30),
  [ADR-007](03-system-design.md#adr-007--auth-parent-jwt-kid-pin).

### DEC-019 — Keep local synthetic upload bytes out of logical backups

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, in the #33 implementation conversation).
- **Context:** F-001/F-026 needs temporary storage and an atomic extraction enqueue.
- **Options considered:** Same-database binary storage, a separate local volume, or
  private EU object storage.
- **Decision:** Use a dedicated PostgreSQL table for sanitized image bytes in the
  local synthetic flow. Provide a logical backup path that excludes its data, and
  verify the exclusion by restoring a dump.
- **Rationale:** Commit the temporary bytes, artifact and queue job together without
  an additional service. Excluding the byte table preserves durable metadata without
  retaining image payloads in the logical backup.
- **Consequences:** Physical snapshots and archived WAL cannot exclude a logged table.
  Keep the synthetic database out of those backups. Real-family image storage and
  applicable backup and retention controls require separate approval.
- **References:** [#33](https://github.com/nonvisual/knowdom/issues/33),
  [DEC-006](#dec-006--photo-only-capture-with-staged-on-device-pii-controls),
  [M1 contracts](14-m1-first-photo-contracts.md).

### DEC-020 — One-hour worksheet review window and local expiry notices

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, in the #35 implementation discussion).
- **Context:** The reviewed M1 contract allowed seven days from upload. M1 can
  test the upload-and-review flow in one sitting and needs an inspectable expiry notice.
- **Options considered:** Keep seven days or expire one hour after upload;
  use a local test inbox or wire up external notification delivery.
- **Decision:** Expire unreviewed worksheets one hour after upload, including
  when extraction stalls or retries. Use the same hard deadline for temporary
  bytes and raw drafts. Record one notice per expired worksheet in the local
  synthetic test inbox.
- **Rationale:** Limit temporary retention and keep M1 delivery simple.
- **Consequences:** Extraction time counts toward the hour. A parent who misses
  the window must capture a new photo. The local notice does not send email or
  push. This supersedes the seven-day worksheet retention rule in D-09 and the
  reviewed M1.01 contract; confirmed evidence keeps its existing lifecycle.
- **References:** [#35](https://github.com/nonvisual/knowdom/issues/35),
  [approval context](https://github.com/nonvisual/knowdom/issues/35#issuecomment-7707021457),
  [M1 contracts](14-m1-first-photo-contracts.md).

### DEC-021 — Let children enter working before the final answer

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, F-013 design request).
- **Context:** A3 includes intermediate calculations. Seeing a worked solution
  after a retry does not let a child practise producing those calculations.
- **Options considered:** Final answer and reveal only, or an exercise that
  requires the child to enter intermediate results before the final answer.
- **Decision and rationale:** Support the second interaction in the design.
  In halbschriftliche Division the partial quotients are part of the task.
- **Consequences:** F-013 must distinguish required working from feedback.
  The proposed M2 timing, supplied split and single combined verdict below
  need maintainer approval before implementation.
- **References:** [A3 curriculum](13-brandenburg-grade-4-mathematics.md),
  [F-013 proposal](15-staged-answers.md).

### DEC-022 — Require explicit M2 mathematics coverage

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, M2 follow-up to PR #70).
- **Context:** M1 proves the journey with A4. The M2 tracker names input
  types but does not say which operations and methods must work.
- **Options considered:** Leave coverage implicit in template expansion or
  enumerate the curriculum backlog and require evidence for each target.
- **Decision and rationale:** Document all four operations, applicable mental,
  semi-written and written methods, staged working and the remaining Brandenburg
  Level C topics for M2. Require progression, grading, hints, common mistakes
  and coverage tests so a working numeric input cannot stand in for a method.
- **Consequences:** M2 needs multiple focused implementation issues and a
  coverage report. M1 remains A4. Formal written division stays at Level D.
  Review individual template rules and taxonomy activation before shipping.
- **References:** [M2 #14](https://github.com/nonvisual/knowdom/issues/14),
  [PR #70](https://github.com/nonvisual/knowdom/pull/70),
  [M2 backlog](16-m2-mathematics.md).

### DEC-023 — One-time merge authorization for the remaining M1 issues

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, approved in the M1 automation discussion).
- **Context:** The remaining [M1 milestone](https://github.com/nonvisual/knowdom/milestone/1)
  issues have a defined scope. Under DEC-004, many would still need a separate human
  approval even after independent review and verification.
- **Options considered:** Keep per-PR approval by tier, replace tiered approval
  repository-wide, or authorize a fixed set of M1 issues once.
- **Decision:** Authorize autonomous implementation and merge across Tiers 1–3 for
  [#36](https://github.com/nonvisual/knowdom/issues/36),
  [#37](https://github.com/nonvisual/knowdom/issues/37), and
  [#39](https://github.com/nonvisual/knowdom/issues/39) through
  [#46](https://github.com/nonvisual/knowdom/issues/46), inclusive, within their
  existing acceptance criteria. The authorization expires per issue on closure,
  even if reopened, and does not extend to other issues added to M1. Preserve
  mechanical tier classification, all applicable verification and evidence, and
  independent review of the current commit.
- **Rationale:** Remove the need to repeat the merge decision on settled work while
  still requiring independent evidence and reserving new decisions for the maintainer.
- **Consequences:** This policy PR and changes to merge policy or its enforcement still
  require human approval. New human-owned decisions and expanded issue scope require
  separate approval. No M1 exception can be used until GitHub enforces and has been
  tested against the conditions in the [merge policy](11-autonomous-development.md#merge-and-escalation-policy).
  Issue [#45](https://github.com/nonvisual/knowdom/issues/45) still needs independent
  EU-route verification before a live synthetic provider test. DEC-004 remains in force
  outside this exception.
- **References:** [M1 milestone](https://github.com/nonvisual/knowdom/milestone/1),
  [verification charter](05-verification-charter.md#step-4--risk-based-auto-merge-gates).

### DEC-024 — Keep pilot worksheets outside OVHcloud system backups

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, hosting and backup discussion).
- **Context:** F-001/F-026 requires temporary worksheets and raw extraction drafts
  to expire. PostgreSQL dump filters cannot exclude tables from a VPS disk backup.
- **Options considered:** Hetzner CX23 with optional backups disabled; OVHcloud
  VPS-1 with PostgreSQL on an excluded additional disk; or VPS-1 with temporary
  payloads in private EU object storage.
- **Decision:** Target OVHcloud VPS-1 in Germany for the hosted pilot. Use separate
  private Scaleway Paris buckets for temporary photos and drafts, and for encrypted
  logical backups of durable data. Keep temporary payloads off the VPS disk.
- **Rationale:** Usage-based storage costs less at pilot scale than renting another
  disk. Deleting a worksheet does not depend on expiry of a whole-server backup.
- **Consequences:** Verify cross-service failures, erasure and recovery before
  launch. DEC-019 still governs local synthetic uploads. This selection neither
  authorizes provisioning or real-family processing nor changes DEC-009 inference.
  Revisit if processing, deletion, reliability or budget requirements cannot be met.
- **References:** [Hosted pilot design](03-system-design.md#hosted-pilot-f-001f-026),
  [local upload issue #33](https://github.com/nonvisual/knowdom/issues/33),
  [family erasure issue #36](https://github.com/nonvisual/knowdom/issues/36).

### DEC-025 — Enforce frontend state boundaries in verification

- **Date:** 2026-12-14
- **Decision owner:** Vladimir Fux (maintainer, PR #76 discussion).
- **Context:** Synthetic screens mix rendering with requests and session persistence.
  The mission runner needs a single owner for progression.
- **Options considered:** Instructions alone; linting state variable names; enforce
  module boundaries and complexity limits with positive and negative fixtures.
- **Decision and rationale:** Adopt the last option. Keep runtime API imports and
  browser storage out of feature views, restrict competing mission state management
  and bound complexity and nesting. Check observable syntax rather than guessing
  intent from names. Keep detailed guidance local and request review after green CI.
- **Consequences:** Separate existing view logic where needed. Reviewers still trace
  behavior; lint cannot establish correct transitions or replace statechart tests.
  This does not authorize new dependencies.
- **References:** [PR #76](https://github.com/nonvisual/knowdom/pull/76),
  [mission UI #41](https://github.com/nonvisual/knowdom/issues/41).

### DEC-026 — Cap open verdict reports in M1

- **Date:** 2026-12-15
- **Decision owner:** Vladimir Fux (maintainer, approved in the #42 implementation discussion).
- **Context:** The dispute statechart requires a per-child cap on open reports.
- **Options considered:** A single open report, three open reports, or no cap.
- **Decision and rationale:** Allow three open reports per child so they can flag
  several issues without leaving the review backlog unbounded. Repeated reports
  for the same attempt use the original case and do not consume additional slots.
- **Consequences:** A fourth distinct report waits until a case closes. Case
  closure and the cooldown after dismissals are deferred to #43; practice is
  unaffected by the cap.
- **References:** [#42](https://github.com/nonvisual/knowdom/issues/42),
  [#43](https://github.com/nonvisual/knowdom/issues/43).

### DEC-027 — Collect exercise feedback without resolving reports in M1

- **Date:** 2026-12-15
- **Decision owner:** Vladimir Fux (maintainer, directed in the #43 implementation discussion).
- **Context:** The child can already report an exercise verdict. The proposed human
  resolution workflow adds work that is unnecessary for collecting feedback.
- **Options considered:** Build manual resolution, wait for model-assisted processing,
  or collect feedback now and leave processing for later.
- **Decision and rationale:** M1 collects feedback so exercises can be improved.
  Keep the existing reason and frozen attempt context and accept one report per
  attempt. Remove the open-case cap because nobody is expected to close cases.
  Do not build human adjudication, progress or coin corrections, child outcome
  notices, or case closure. This supersedes DEC-026 and the M1 resolution portion
  of DEC-003; the frozen rule still governs deterministic comparison.
- **Consequences:** Reports can inform improvements without changing any child's
  past results. Future processing should be model-driven; its scope and authority
  need a separate decision. This does not authorize model calls or model changes to
  grading, progress, or rewards.
- **References:** [#43](https://github.com/nonvisual/knowdom/issues/43),
  [#42](https://github.com/nonvisual/knowdom/issues/42).

### DEC-028 — Use a real local vision model for M1 synthetic verification

- **Date:** 2026-12-15
- **Decision owner:** Vladimir Fux (maintainer, in the #45 and #46 scoping conversation).
- **Context:** The hosted OpenAI smoke and fake-only local journey do not give
  the maintainer a full local run that exercises real worksheet extraction.
- **Options considered:** Keep the hosted smoke and fake-only journey; or
  start with real on-device inference for both synthetic verification issues
  and defer hosted provider verification.
- **Decision:** Use a real local vision model for the #45 upload-to-review
  E2E and for the #46 full synthetic photo-to-mission-to-result E2E for now.
  Keep the deterministic fake available for repeatable automated checks.
- **Rationale:** Exercise real image transcription and the app's handling of
  model output without depending on hosted credentials or an approved route.
- **Consequences:** Supersedes the hosted smoke and fake-only E2E assignments
  in DEC-009, DEC-010 and DEC-023 for these issues. Local evidence does not verify a
  hosted route or authorize real-family photos. ADR-002 still applies before
  any hosted worksheet inference.
- **References:** [#45](https://github.com/nonvisual/knowdom/issues/45),
  [#46](https://github.com/nonvisual/knowdom/issues/46),
  [DEC-009](#dec-009--openai-extraction-provider-for-m1-selected-by-configuration),
  [DEC-010](#dec-010--locally-runnable-m1-with-local-only-email-delivery).

### DEC-030 — Plan practice from a whole worksheet and due history

- **Date / owner:** 2026-12-15, Vladimir Fux, in the [#84](https://github.com/nonvisual/knowdom/issues/84)
  implementation discussion, following [#82](https://github.com/nonvisual/knowdom/pull/82).
- **Context:** The pixel allowlist prevented manual local testing; a single
  calculation cannot represent a page of mixed work.
- **Options:** Addition only or all four operations; strict priority, equal
  shares or reserved slots; automatic release or one parent confirmation.
- **Decision:** Accept custom identifier-free test photos with local Ollama,
  including mixed addition, subtraction, multiplication and division with
  remainders. Show calculations and marks together, flag unreadable or
  unsupported work and retain one confirmation. Automatically choose fresh
  verified variants from mistakes (6), correct work (4) and due history (2).
  Redistribute empty slots in that priority order. This initial allocation
  protects review time without losing focus on mistakes; revisit it later.
- **Consequences:** Supersedes the single-item local restriction in DEC-028
  and the single-item practice scope. Fixtures remain test evidence only.
  Keep the existing photo attestation, deletion, local-only processing,
  deterministic grading and once-daily topic review rules. No hosted or
  real-family pilot approval. Human review required.

### DEC-031 — Review rows, combine pages and remember skills

- **Date / owner:** 2026-12-15, Vladimir Fux, [#84](https://github.com/nonvisual/knowdom/issues/84).
- **Context:** The handwritten test returned plausible but incorrect marks.
  Selecting only the newest receipt and first answer also lost useful evidence.
- **Options:** Edit, exclude or retake; prioritize teacher marks or arithmetic;
  newest, pooled or separate pages; first attempt or whole-block ratings;
  broad topics or operation-specific review; daily history or waiting.
- **Decision and rationale:** Adopt the [worksheet flow](17-worksheet-practice.md).
  Exclusion keeps review short without inventing evidence. Use the whole day's
  work so early success cannot hide later difficulty. Preserve variant skill,
  pool new pages, resume unfinished practice and fill quiet days from history.
- **Consequences:** Supersedes the first-rating policy in ADR-004, all-or-none
  page review and the single-source constraints of M1. One daily review per
  child and skill. Use the reference FSRS implementation rather than maintaining
  a separate algorithm. LLM diagnosis is future work, not a grading authority.
  Human review required.

### DEC-032 — Show processing time and carry the parent language into sign-in

- **Date / owner:** 2026-12-15, Vladimir Fux, [PR #85](https://github.com/nonvisual/knowdom/pull/85).
- **Context:** Parents could not tell when extraction finished, and English
  setup opened a German sign-in page on a previously paired browser.
- **Options:** Manual refresh or automatic status with an estimated wait;
  default language or the parent's selected language.
- **Decision and rationale:** Show an average-based estimate, announce readiness
  and open review automatically. Keep the chosen language on the sign-in link
  and make the existing pairing form reachable from the locked screen.
  Let parents and children switch languages in place without losing work.
- **Consequences:** Only a server response signals completion. A new code
  replaces the outstanding code, never the PIN. Switching the browser's
  pairing still requires a valid code. Human review required.

### DEC-033 — Give parents session results and progress advice

- **Date / owner:** 2026-12-15, Vladimir Fux, [#86](https://github.com/nonvisual/knowdom/issues/86).
- **Context:** A worksheet-linked score hides retries, progress across sessions
  and what to practise next. Several pages can contribute to one mission.
- **Options:** Latest result or history alone vs both; elapsed vs active time;
  weekly, monthly or lifetime evidence; manual vs automatic updates; advice
  vs changing tomorrow's mission.
- **Decision and rationale:** Adopt the [four-stage parent flow](18-parent-dashboard.md).
  Start with saved results so parents need not wait for inference. Use active
  time and 30 days of evidence to explain patterns without counting long breaks.
  Keep earlier summaries. Offer advice without overriding the scheduler.
- **Consequences:** Supersedes DEC-002's F-003 deferral for this scope only.
  Separate schoolwork comparisons are future work. The weekly digest remains
  separate. Resolve generated-content safeguards and data retention before
  implementing affected stages. Human review required.
