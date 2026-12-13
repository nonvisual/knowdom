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

### DEC-002 — Simplify pilot review, insights, disputes, and kid loop

- **Date:** 2026-12-13
- **Decision owner:** Vladimir Fux (project owner)
- **Context:** The feature-map review found friction in parent confirmation and excessive
  MVP scope in inferred insights, automated triage, and kingdom presentation. A single
  daily mission would also prevent a motivated kid from continuing.
- **Options considered:** Keep the existing review and one-mission-per-day plan with
  all insights and triage in MVP; or simplify the parent and kid loops while deferring
  advanced inference, triage automation, and kingdom presentation.
- **Decision:** Make F-002 confirmation one action for the common accepted draft, with
  corrections optional. Defer F-003 WeakTopicsDashboard, including LLM identification
  of weak topics; retain deterministic topic data for missions and the weekly digest.
  Defer F-006 LLM-assisted triage, but retain F-014/F-028 deterministic re-adjudication and
  maintainer review in MVP. F-011 MVP is mission access, treasury/economy, and
  simple stats only, with no kingdom customization or visualization. F-012 has a
  bounded default daily mission and permits kid-initiated additional bounded missions
  the same day.
- **Rationale:** Reduce parent friction and implementation complexity without removing
  the verdict safety path or preventing voluntary practice.
- **Consequences:** Extra missions need distinct identities, per-mission limits and
  idempotent rewards under the existing daily earn cap. Maintainers handle unresolved
  disputes without model classification in MVP. Rich weak-topic inference, automated
  dispute triage, and visual kingdom presentation can be revisited later. This
  supersedes the v1 visual-kingdom assumption in D-20 of docs/08; prior review
  findings remain historical.
- **References:** [docs/02-feature-map.md](02-feature-map.md),
  [docs/04-statecharts.md](04-statecharts.md), [docs/06-mvp-scope.md](06-mvp-scope.md);
  feature-map review, [PR #6](https://github.com/nonvisual/knowdom/pull/6).
