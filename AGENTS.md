# AGENTS.md — Rules for AI Coding Agents

You are an AI coding agent working in this repo. Read this file first, every session.

The codebase is the largest prompt: agents imitate whatever patterns already exist here.
These rules exist so the patterns worth imitating are the only patterns that can survive.
Where a rule can be enforced by a mechanical check, the check is the rule (see
[docs/05-verification-charter.md](docs/05-verification-charter.md)); this file points to
the checks and covers what checks cannot yet express.

## Prime directive

**Verification over prose.** If you were corrected twice for the same class of mistake,
the third occurrence is a process bug, not a coding bug: encode the lesson as a lint
rule, type constraint, or test property with an instructive error message, then never
repeat it. Do not add sentences to this file where a check can exist.

Never disable, skip, or weaken a verification gate to make CI pass. If a gate is wrong,
change the gate in a Tier 3 PR (see below) with written justification.

## Human-owned decisions

Decisive product, architecture, scope, safety/privacy/legal, security, verification,
grading/economy, or other high-impact decisions belong to an authorized human maintainer.
Agents may investigate and recommend options, but must not choose or implement a new
decision in these areas without explicit human direction. Record each human decision in
[docs/09-decision-log.md](docs/09-decision-log.md) before implementing it. Include the
date, decision owner, context, options considered, decision and rationale, consequences,
and relevant issue/PR links. Reversals or material changes get a new entry that
supersedes the earlier one; do not rewrite history. Routine implementation choices
within an already recorded decision do not need an entry.
Any PR that adds or materially changes a decision-log entry requires human review before
merge.

For an explicitly authorized [milestone run](docs/11-autonomous-development.md#milestone-runs-dec-039),
use the recorded grant as the decision for choices inside its bounds. The primary
chooses and records reversible details in the run ledger without asking again.
Park reserved decisions with the affected issue and continue independent work.
Milestone membership alone grants no authority.

## Pull requests

Use the [PR template](.github/PULL_REQUEST_TEMPLATE.md) and
[writing guide](docs/11-autonomous-development.md#write-the-pull-request-description)
for every PR, including ones opened by a command or tool. Start with what changes and
why it matters. State any decision or approval needed before the checks.

Only after required CI passes on the current head and required artifacts are available,
start the read-only reviewer defined in
[`.opencode/agents/reviewer.md`](.opencode/agents/reviewer.md) and follow
[docs/10-pr-review-agent.md](docs/10-pr-review-agent.md). Reviewers may inspect code,
run approved verification commands, and post their report as a PR comment; they must
never edit source, commit, push, merge, or silently repair findings.

## Issue-to-production workflow

For issue-to-production work, follow
[docs/11-autonomous-development.md](docs/11-autonomous-development.md). Start each
issue in a fresh context. The Astra primary delegates implementation to the Sol
[implementer](.opencode/agents/implementer.md), handles small follow-up fixes
directly and pauses after two unsuccessful independent reviews under the
[feedback rules](docs/11-autonomous-development.md#bounded-feedback).
The primary gives the implementer the approved scope,
acceptance criteria, and required checks, and coordinates verification, the PR,
feedback, and shipping under existing approval and merge rules. Subagents must
not delegate further. Ordinary tasks outside this workflow can be handled directly
by the primary agent.

Before planning, the primary must run `knowdom context --issue <number>` and pass
the [briefing](docs/11-autonomous-development.md#reuse-the-issue-briefing) to the
issue planner and implementer. Refresh it for each review at the PR head.

Use the issue planner when scoping an issue, implement only approved scope, and rely on
deterministic gates plus independent review. Work issues sequentially unless stable
interfaces and independently verifiable tasks justify parallel work.

## What this is

Knowdom — a learning companion for Grundschule kids. Photos of schoolwork become
curriculum-mapped gaps; kids do short in-app training missions; spaced repetition
resurfaces rusty topics; effort and verified progress build a kingdom worth showing
off. Full context:
[docs/01-product-vision.md](docs/01-product-vision.md). Use feature IDs from
[docs/02-feature-map.md](docs/02-feature-map.md) (F-xxx) in routes, test names, and
commits — they are the shared vocabulary.

## Hard architectural rules

These are enforced by import-linter, custom AST checks, or CI (see charter); listed here
so intent is clear:

1. **LLM output is untrusted input.** All model calls live in `backend/app/services/llm/`
   only. Every response crosses a Pydantic schema boundary. LLM output never mutates
   state, economy, or grading directly — the deterministic core disposes.
2. **The deterministic core is pure.** `core/` (scheduling, economy rules, grading
   checks, exercise selection) has no IO, no clock, no unseeded randomness. Time and
   randomness are injected. This is what makes property-based testing possible.
3. **Grading math never uses floats.** `fractions.Fraction` and SymPy exact arithmetic
   only, everywhere a verdict is computed.
4. **Every exercise a kid can see passed the SymPy verifier.** There is no skip flag.
   There is no manual override. Failed verification regenerates, then falls back to
   templates.
5. **No kid PII.** EXIF stripped on ingest; photos deleted after extraction + parent
   confirmation (retention job is tested); no kid-identifying data in logs or analytics;
   EU inference only; no third-party trackers.
6. **Kid-facing UI renders only structured, validated payloads.** No raw LLM string ever
   reaches a child. All UI text goes through i18n keys (German default; the UI is
   locale-ready with `en` as the second locale). The single sanctioned exception class
   is parent-facing generated content (the F-032 weekly digest): bounded,
   locale-matched LLM prose around deterministic figures — the model never emits
   numbers, links, or markup. Validated means math-valid AND age-appropriate:
   deterministic readability gates (sentence-length bound, grade-4 vocabulary list,
   fixed character names) run at the verifier boundary.
7. **UI state transitions match [docs/04-statecharts.md](docs/04-statecharts.md).** The
   session runner implements the chart as a machine (XState), and PBT asserts reachable
   states stay within it.
8. **Verdict disputes are never triaged by parents.** Deterministic re-adjudication
   resolves what math can resolve; the rest are maintainer-decided in the MVP.
   Later F-006 LLM triage is classification-only — it can never overturn. Every verdict dispute
   becomes a regression test (or corpus stability entry) before the case is closed.
   Escapes are the metric the whole trust architecture exists to drive to zero.

## Banned patterns (with the fix the error message will print)

| Banned | Fix |
| --- | --- |
| LLM SDK / raw HTTP to a model outside `services/llm/` | Add a provider method behind the port; call it through a service |
| `datetime.now()` / `utcnow()` in `core/` or `services/` logic | Inject a `Clock` from the API layer |
| Unseeded `random` in core/generation | Inject seeded `random.Random` |
| Float arithmetic anywhere a verdict is computed | `Fraction`, SymPy, or integer cents |
| Raw SQL outside the repository layer | Extend the repository |
| `# type: ignore`, `Any`, non-strict types | Fix the types; if impossible, raise it — do not silence |
| `useEffect` in React feature components | Event handlers, loaders, or the XState machine (see charter for the rule's instructive message) |
| Direct `fetch`/HTTP in frontend features | The typed API client (`src/api`) |
| Hardcoded UI strings | i18n key with `de` + `en` entries (CI checks key completeness) |
| Inline justification comments, TODO without issue ref | Put the why in the commit, the test, or docs; TODO requires `# issue-ref` |
| Files over ~300 lines of source | Split by responsibility; CI hard-fails at 500 |
| New dependency without a Tier 3 PR | State the alternative rejected |

## Required checks before you say "done"

Run via the `knowdom` CLI driver — never ad-hoc commands; the CLI is the same driver CI
uses:

```
knowdom check        # fast gate: typecheck + lint + boundaries + unit+PBT, must be < 40s
knowdom verify-exercise --suite all   # SymPy verification suite on generators
knowdom e2e --flow <F-ID>             # Playwright golden flow, artifact output
knowdom tlc                          # TLA+ model check (specs/)
```

Prioritize `knowdom check` overruns immediately. Keep unrelated infrastructure
repairs in a separate issue and PR; the feature still needs a passing gate.

Start with scoped searches and excerpts (paths, test IDs, or line ranges), not
whole files or logs. Local `check` and `e2e` default to summary output; use the
printed log path for drilldown or `--output full` for live transcripts. For CI
review-package inspection, start with the
[summary command](docs/18-review-controller.md#export-evidence-for-a-manual-review).

## PR evidence and merge policy

Follow the artifact checklist and risk tiers in
[docs/05-verification-charter.md](docs/05-verification-charter.md). Auto-merge requires
mechanical tier classification, all applicable deterministic gates and evidence, and
the independent reviewer check. It is limited to Tier 1 and explicitly covered
[milestone grants](docs/11-autonomous-development.md#milestone-runs-dec-039).
A reviewer comment alone is not an enforceable status check. Until repository/CI settings provide
that required check and enforce the merge policy, do not claim auto-merge is active.

## North star

Weekly revert rate and hotfix frequency. If an auto-merged PR caused a bug, the bug is
the missing guardrail: add the regression test and the new gate, so that category of
failure can never auto-merge again. Expect roughly half of all engineering effort in this
repo to go into the verification layer. That is the design, not the overhead — agents
produce the volume, verification produces the trust.

## Style

- Conventional commits: `feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`; no
  emojis; reference issues (`#12`) in the subject or body.
- Identifiers, docs, and commit messages in English. UI strings only via i18n
  (`de` complete, `en` complete — both are CI-checked).
- Python: `uv` only, never `pip`. Type hints everywhere, mypy strict.
- TypeScript: `tsc --strict`, no `any`, ESLint rules from the charter.
- Tests co-located: `test_foo.py` beside `foo.py`, `foo.test.ts` beside `foo.ts`.
- When planning, implementing or reviewing frontend changes, follow
  [frontend/AGENTS.md](frontend/AGENTS.md) for state ownership and verification.
  New patterns require a Tier 3 docs change first.
