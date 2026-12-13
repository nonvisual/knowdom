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
