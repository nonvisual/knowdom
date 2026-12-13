# Knowdom

A learning companion web app for Grundschule families: photograph what happened in school,
train the gaps in-app, revisit rusty topics with spaced repetition, and build a kingdom
worth showing off.

**Status: planning phase.** This repo currently contains product and engineering
documentation only. Runtime code starts after doc review with
[docs/06-mvp-scope.md](docs/06-mvp-scope.md) as the plan of record.

This is a gen-AI-first repository: agents write the code, a deterministic verification
layer decides what ships. The verification layer (lint-as-law, property-based testing,
TLA+ model checking, runtime verification with artifact review, tiered auto-merge) is a
product feature of this repo, not overhead. See [AGENTS.md](AGENTS.md) and
[docs/05-verification-charter.md](docs/05-verification-charter.md).

## Documentation index

| Doc | Contents |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Rules for AI coding agents. The codebase is the largest prompt; this file is its grammar. |
| [docs/01-product-vision.md](docs/01-product-vision.md) | Product definition, personas, principles, legal constraints, non-goals. |
| [docs/02-feature-map.md](docs/02-feature-map.md) | Every user-facing feature with a stable ID. Shared vocabulary for code, tests, and agents. |
| [docs/03-system-design.md](docs/03-system-design.md) | Architecture, stack decisions (ADRs), module boundaries, data model, pipelines. |
| [docs/04-statecharts.md](docs/04-statecharts.md) | User-visible state machines: mission loop, artifact pipeline, economy ledger, verdict disputes. |
| [docs/05-verification-charter.md](docs/05-verification-charter.md) | The verification layer: static gates, PBT catalog, runtime verification, TLA+ targets, CI auto-merge tiers, revert-rate north star. |
| [docs/06-mvp-scope.md](docs/06-mvp-scope.md) | MVP cut, acceptance criteria, KPIs (including the verifier escape rate), pilot plan, risk register. |
| [docs/07-curriculum-taxonomy.md](docs/07-curriculum-taxonomy.md) | The frozen grade-4 math topic ontology: schema, versioning, seed outline, Zahlenraum constraints. |
| [docs/08-open-decisions.md](docs/08-open-decisions.md) | Decision register: every review finding and the decision taken, with veto path. |
| [docs/09-decision-log.md](docs/09-decision-log.md) | Human-owned, high-impact decisions and their rationale. |
| [docs/10-pr-review-agent.md](docs/10-pr-review-agent.md) | Read-only PR review process, evidence requirements, verdicts, and escalation triggers. |
| [docs/11-autonomous-development.md](docs/11-autonomous-development.md) | Issue-to-PR workflow, agent roles, progressive disclosure, and tiered merge prerequisites. |
| [docs/12-mvp-vertical-milestones.md](docs/12-mvp-vertical-milestones.md) | Photo-first vertical MVP checkpoints: integrated demos, feature allocation, recordings, and exit evidence. |
| [docs/reviews/](docs/reviews/) | Reviews of record, kept verbatim as the audit trail. |

## Stack (decided in docs/03)

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Postgres (local Postgres for development; production vendor pending), uv
- **Frontend:** TypeScript, React SPA (Vite), i18n-first with German as default locale
- **Verification:** ruff + mypy strict + import-linter + custom AST checks, Hypothesis and
  fast-check (PBT), Playwright (CDP) runtime verification, TLA+ / TLC in CI, custom
  `knowdom` CLI driver
- **Hosting:** Platform decision pending; [candidate comparison and pilot gates](docs/03-system-design.md#runtime-and-deployment)

## License

Code, documentation, and data in this repository are licensed under
[AGPL-3.0](LICENSE). Copyright (c) 2026 Vladimir Fux. As the sole copyright
holder, the project owner may relicense future versions; contributions are
accepted under the repository license.

## Conventions

Conventional commits (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`), no emojis,
issue references in commits. Agents and humans follow [AGENTS.md](AGENTS.md).
