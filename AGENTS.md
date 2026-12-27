# AGENTS.md — Rules for AI Coding Agents

You are an AI coding agent working in this repo. Read this file first, every session.

## Start here

| Task | Read first |
| --- | --- |
| Create, triage, pick up or update an issue | [Backlog and statuses](docs/11-autonomous-development.md#backlog-and-statuses) · [Live dashboard](https://github.com/nonvisual/knowdom/issues/236) |
| Discuss a feature or investigate a regression | [Product discovery, delivery and repair](docs/11-autonomous-development.md#product-discovery-delivery-and-repair) |
| Plan an issue | [Planning an issue](docs/11-autonomous-development.md#planning-an-issue) · [Issue briefing](docs/11-autonomous-development.md#reuse-the-issue-briefing) |
| Implement approved scope | [Implementing an issue](docs/11-autonomous-development.md#implementing-an-issue) · [Boundary regressions](docs/05-verification-charter.md#boundary-regressions) |
| Verify changes | [Required local checks](#required-checks-before-you-say-done) · [PR evidence checklist](docs/05-verification-charter.md#pr-evidence-checklist-artifact-review) |
| Review evidence | [Review procedure](docs/10-pr-review-agent.md#review-procedure) · [Review modes](docs/10-pr-review-agent.md#manual-and-unattended-review) |
| Prepare or ship a PR | [PR writing guide](docs/11-autonomous-development.md#write-the-pull-request-description) · [Merge and escalation policy](docs/11-autonomous-development.md#merge-and-escalation-policy) |
| Ship related changes together | [Stack atomic PRs](docs/11-autonomous-development.md#stacked-pull-requests), request one human review on the cumulative PR, then squash-merge the approved stack without another prompt. |

Use the [feature map](docs/02-feature-map.md) for shared F-IDs and the
[repository index](docs/repository-index.md) to find relevant design, decisions,
code and tests. For frontend work, follow [frontend/AGENTS.md](frontend/AGENTS.md).

When filing through the CLI or API, use the same [issue templates](.github/ISSUE_TEMPLATE/)
and set the hierarchy, labels and dependencies. Read back the live issue.

Start with the user's journey. Challenge missing natural variations and needless
complexity before coding. When different answers would materially change the outcome,
ask 1–3 concrete questions with a recommendation. Stop once the outcome is clear;
resolve routine details independently. For user-facing changes, arrange independent
[product acceptance](docs/05-verification-charter.md#product-acceptance) before handoff.

## Write for the reader

Use plain language in documentation, issues, pull requests, decision records,
review comments and reports. Write for someone who hasn't followed the conversation.

- Start with what the reader needs to know or decide. Explain why it matters.
  Make clear what works today, what you propose and what remains uncertain.
- Name who does what. Prefer familiar verbs and one idea per sentence.
  Keep the words that explain how one step leads to the next.
- Use the same name for the same thing. Explain unfamiliar terms on first use.
  Put internal identifiers and implementation details after the explanation.
- Give a concrete example when a rule is hard to picture. Show what changes
  when the input changes or something goes wrong.
- Use headings that answer readers' questions. Number steps when order matters.
  Use bullets for choices and tables for comparisons.
- Make a target system design readable on its own. Show the system boundary,
  components, interfaces, data ownership and deployment. Trace a request through
  the system, including failures. Explain key trade-offs. Keep migration plans
  and comparisons with the current implementation separate.
- Before sharing, read the text aloud. Rewrite anything that requires a second
  reading. Check that the reader can tell what happens, why and what to do next.

See [Google's guide to clear sentences](https://developers.google.com/tech-writing/one/short-sentences)
and [Microsoft's writing tips](https://learn.microsoft.com/en-us/style-guide/top-10-tips-style-voice).

## Prime directive

**Verification over prose.** If you were corrected twice for the same class of mistake,
the third occurrence is a process bug, not a coding bug: encode the lesson as a lint
rule, type constraint, or test property with an instructive error message, then never
repeat it. Do not add sentences to this file where a check can exist.

Never disable, skip, or weaken a verification gate to make CI pass. If a gate is wrong,
change it in a [Tier 3 PR](docs/05-verification-charter.md#step-4--risk-based-auto-merge-gates)
with written justification.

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

## Stop conditions

Stop affected work when scope is materially ambiguous, a human-owned decision is
unrecorded, or a proposed repair would exceed approved scope. Follow the
[feedback pause](docs/11-autonomous-development.md#bounded-feedback) and
[mandatory review escalations](docs/10-pr-review-agent.md#mandatory-human-escalation).
Do not ship when the [merge policy](docs/11-autonomous-development.md#merge-and-escalation-policy)
cannot establish eligibility.

## Hard architectural rules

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
   EU processing for hosted use; no third-party trackers. For private MVP
   checks, follow [the local testing boundary](docs/verification/pilot.md#private-mvp-checks).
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

See the [static gates](docs/05-verification-charter.md#step-2--every-rule-that-can-be-a-gate-is-a-gate)
for banned patterns and their fixes, and the
[implementation conventions](docs/05-verification-charter.md#implementation-conventions)
for style and tooling.

## Required checks before you say "done"

Run via the `knowdom` CLI driver — never ad-hoc commands; the CLI is the same driver CI uses:

```
knowdom check                         # typecheck + lint + boundaries + unit+PBT; warn at 40s, fail at 90s
knowdom verify-exercise --suite all   # SymPy verification suite on generators
knowdom e2e --flow <F-ID>             # Playwright golden flow, artifact output
knowdom tlc                          # TLA+ model check (specs/)
```

Prioritize `knowdom check` overruns immediately. Keep unrelated infrastructure
repairs in a separate issue and PR; the feature still needs a passing gate.
