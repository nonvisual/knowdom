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

## Pull request review

Use the read-only reviewer defined in
[`.opencode/agents/reviewer.md`](.opencode/agents/reviewer.md) and follow
[docs/10-pr-review-agent.md](docs/10-pr-review-agent.md). Reviewers may inspect code,
run approved verification commands, and post their report as a PR comment; they must
never edit source, commit, push, merge, or silently repair findings.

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
knowdom check        # fast gate: typecheck + lint + boundaries + unit+PBT, must be < 30s
knowdom verify-exercise --suite all   # SymPy verification suite on generators
knowdom e2e --flow <F-ID>             # Playwright golden flow, artifact output
knowdom tlc                          # TLA+ model check (specs/)
```

If `knowdom check` takes longer than 30 seconds, fixing the feedback loop is the task of
the day — agents iterate against this gate, slow gates mean unverified agents.

## PR evidence (artifact review, not diff review)

Your PR description must contain the evidence, not claims:

- UI change: an independent verification subagent drives the local UI against
  synthetic fixtures and records the changed flow via `knowdom e2e --flow <F-ID>`.
  Attach the video to the PR or link the recording artifact from the PR, with the
  tested commit SHA (see docs/05).
- State change: link to the statechart section you changed + TLC output if specs touched
- LLM boundary change: PBT run output including the injection corpus
- Schema change: migration + round-trip test output
- Core logic change: Hypothesis run with seeds + coverage delta
- Verdict/grading change: Tier 3. Always. Human approval required regardless of size.

## Auto-merge tiers (CI classifies mechanically, not by your description)

| Tier | Criteria (checked by CI script) | Policy |
| --- | --- | --- |
| 1 (~70%) | Only UI feature modules **outside trust-critical folders** (`features/mission`, `features/exercise`), tests, docs, i18n additions; diff < 300 lines; adds/updates tests; all gates green; independent review agent pass | Auto-merge via merge queue |
| 2 (~20%) | Shared utilities, API routes, refactors 300–800 lines, trust-critical frontend folders, exercise template data; all gates green | Cooldown + human skim of CI artifacts |
| 3 (~10%) | `auth/`, account/data-erasure flows, DB migrations, CI/CD, verification gates themselves, economy/grading/verifier code, `specs/`, taxonomy version bumps, `docs/09-decision-log.md`, any diff > 800 lines | Human approval, no exceptions |

Blast-radius notes specific to this product: anything a kid sees a verdict through, and
anything the economy or the ledger touches, is Tier 3 — a wrong "wrong" in front of a
9-year-old is a product-ending event, not a bug.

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
- One pattern per concern: server state via the typed API client + TanStack Query;
  session-runner state via XState; forms via the shared form module. If you need a new
  pattern, that is a Tier 3 docs change first.
