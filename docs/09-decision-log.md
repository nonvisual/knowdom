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

### DEC-011 — Brandenburg curriculum for the pilot

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; selected Brandenburg in the
  issue #12 implementation discussion).
- **Context:** The pilot needs one state curriculum to review the mapping from
  photographed schoolwork to Knowdom's versioned topics.
- **Options considered:** Choose a pilot Bundesland or defer the choice and leave
  the M1 taxonomy subset unreviewed.
- **Decision:** Use Brandenburg as the pilot Bundesland.
- **Rationale:** Align the topic set to the selected pilot curriculum. The
  photographed and parent-confirmed item still determines the first practice
  topic.
- **Consequences:** Review the M1 subset against the Brandenburg provisions of
  the joint Berlin-Brandenburg framework and the KMK primary standards. This
  choice leaves individual topic entries and prerequisite edges subject to
  maintainer review before freezing the subset.
- **References:** [Issue #12](https://github.com/nonvisual/knowdom/issues/12),
  [curriculum taxonomy](07-curriculum-taxonomy.md). DEC-012 expands the review
  from the first-photo subset to the whole grade-level curriculum.

### DEC-012 — Review the full fourth-grade mathematics taxonomy for M1

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; expanded the scope in the
  issue #12 implementation discussion).
- **Context:** The first-photo fixture only needs written addition, but the
  taxonomy also defines the topics that Knowdom can recognize from other
  photographed schoolwork.
- **Options considered:** Review only the first-photo topic and its
  prerequisites, or review the full fourth-grade mathematics topic set.
- **Decision:** Use the whole fourth-grade mathematics curriculum for the
  taxonomy, with Brandenburg as selected in DEC-011.
- **Rationale:** Make the taxonomy useful across the range of fourth-grade
  schoolwork rather than limiting the eligible topics to one demonstration.
- **Consequences:** Review all topics before freezing `taxonomy/v0.1`. This
  expands curriculum coverage, not the first-photo journey or the
  exercise types required in M1. DEC-008 still governs the first mission:
  one parent-confirmed fixture topic seeds one verified practice block.
- **Review:** The owner authorized proceeding with the full Brandenburg
  crosswalk after reviewing the proposal in the issue #12 implementation
  discussion on 2026-12-13.
- **References:** [Issue #12](https://github.com/nonvisual/knowdom/issues/12),
  [Brandenburg curriculum review proposal](13-brandenburg-grade-4-mathematics.md).

### DEC-013 — Leave curriculum selection configurable by parents

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner; directed in the issue #12
  implementation discussion).
- **Context:** The pilot is aligned to Brandenburg, but future families may
  need a different supported curriculum.
- **Options considered:** Hardcode Brandenburg, add a parent setting to M1, or
  keep the M1 pilot setting configurable and preserve a future parent choice.
- **Decision:** Preserve the ability for a parent to choose a supported
  curriculum in a future release. M1 uses the configured Brandenburg default.
- **Rationale:** Curriculum selection can change without rewriting where
  earlier work was mapped or how an earlier verdict was reached.
- **Consequences:** Store curriculum identity and the taxonomy version with
  topic references. A future selection changes new work only; cross-curriculum
  migrations and selection UI are outside this handoff.
- **References:** [Issue #12](https://github.com/nonvisual/knowdom/issues/12),
  [M1 contracts](14-m1-first-photo-contracts.md#scope-ids-and-versioning).
