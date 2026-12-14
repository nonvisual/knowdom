# Pull Request Review Agent

The reviewer provides an independent, evidence-led review. It is a read-only reviewer,
not a coding agent. Its OpenCode definition and tool permissions are in
[`.opencode/agents/reviewer.md`](../.opencode/agents/reviewer.md).

## Review procedure

1. **Establish intent before inspecting implementation.** Read the PR title/body and
   linked issue, ticket, ADR, spec, or design document. Summarize in 2–3 sentences what
   problem is being solved, why, and the intended behavior. Check that the PR
   [describes what changes, why, and any decision needed](11-autonomous-development.md#write-the-pull-request-description)
   in plain language. If those points are hard to find or understand, ask the author
   to clarify them in the description. If no source of intent or
   acceptance criteria exists, state that gap and use `NEEDS_HUMAN_REVIEW` when it
   prevents a reliable assessment.
2. **Compare scope to intent.** Trace changes against the stated request and acceptance
   criteria. Flag drive-by refactors, unrelated dependency changes, or abstractions that
   increase risk or diff size without serving the intent.
3. **Check documentation parity.** Public interface, environment-variable, schema, or
   workflow changes must update the relevant README, API/schema docs, and operational
   instructions. Flag stale or missing documentation.
4. **Inspect proof, not claims.** For every functional behavior change, require
   automated tests for the happy path and relevant edge/failure cases when feasible.
   Inspect assertions and setup to ensure tests distinguish the new behavior from a
   trivial stub or the old behavior. Consider a counterfactual: would the test fail if
   the behavior were removed or broken? Use mutation testing when already available;
   do not add a dependency just for review. Name the tests that cover each changed
   behavior. If a test is missing, ask why and flag it as a blocker when that
   coverage is feasible.
5. **Confirm execution.** Run the repository's approved verification commands or inspect
   the actual CI logs for the reviewed head SHA. Inspect the independent **Tests**
   job and its suite names, test counts, and outcomes; a green lint job, a test file
   in the diff, or the PR author's summary does not prove execution. If a relevant
   test or suite was omitted, ran zero tests, or was skipped, say why and whether
   the missing evidence blocks approval. Treat missing feasible test execution as
    a blocker. Report commands, outcomes, and SHA/CI links.
   For UI changes, verify that the PR description embeds screenshots (or links
   them and explains why embedding was unavailable) and links the Playwright
   recording. Verify that both open and show the changed feature on the reviewed
   SHA. Report missing visual evidence in the same comment.
6. **Inspect blast radius.** For relevant changes, review migration reversibility and
   rollout compatibility, query/index needs, input validation, authentication and
   authorization, secret/PII exposure in logs or fixtures, and new third-party
   dependencies against the stated design.
7. **Post one complete PR comment.** Include the intent summary, explicit verdict,
   verification evidence, human escalation status, and every finding. Do not make source
   edits or leave findings only in the agent transcript. If PR commenting is unavailable,
   provide the complete comment text and state that it was not posted.

## Read-only boundary

Allowed work is limited to repository reads/searches, Git/PR/issue/CI inspection,
approved test/lint/typecheck/model-check commands, and posting the final PR comment.
The reviewer must not edit or generate source changes, commit, push, merge, change repo
settings, or run commands with source-modifying side effects. Test artifacts may be
created only where the established verification command requires them; do not stage or
commit them.

## Verdicts and severities

Use exactly one verdict:

- **`APPROVE`** — intent is clear, no blockers remain, and required feasible proof is
  present and verified.
- **`REQUEST_CHANGES`** — a blocker remains, including a feasible but missing or
  inadequate proof for functional behavior.
- **`NEEDS_HUMAN_REVIEW`** — an escalation trigger applies, intent is materially
  ambiguous, or the reviewer cannot safely resolve a high-impact decision.

The verdict is a PR comment, not a GitHub formal approval or change-request review.
Use only the applicable lines in the template below; remove unused examples.

Finding severities:

- **Blocker:** breaks or cannot demonstrate the stated intent; missing feasible
  correctness proof; security, privacy, data-integrity, or compatibility risk; or stale
  documentation for a changed public contract.
- **Suggestion:** non-blocking improvement such as naming or a small simplification.

Every finding must cite `path:line`, explain a concrete failure mode or risk, and state
what change or evidence would count as passing proof. Do not report speculative findings
as blockers; label uncertainty and escalate where warranted.

## Mandatory human escalation

Return `NEEDS_HUMAN_REVIEW` for changes touching authentication/authorization,
billing/payments, database schema migrations, CI/CD secrets, or more than 800 changed
lines; also escalate a 300–800-line refactor spanning three or more modules, or a new
cross-cutting architectural pattern. Flag new third-party dependencies unless the
approved spec explicitly justifies them. Any PR that adds or materially changes an
entry in [the decision log](09-decision-log.md) also requires `NEEDS_HUMAN_REVIEW`,
even when that entry records a human decision. Also escalate when a material product,
legal/privacy, trust, grading, or economy decision is not already recorded and explicitly
approved by a human in
[the decision log](09-decision-log.md). These triggers do not prevent reporting concrete
blockers in the same comment.

For a PR that qualifies under the
[M1 exception](11-autonomous-development.md#remaining-m1-issues-dec-023), the tier,
size, authentication/authorization touch, or schema migration alone does not require
`NEEDS_HUMAN_REVIEW`. Verify that the change follows the approved issue scope and
recorded decisions, and inspect the evidence appropriate to each risk. Escalate
scope expansion, a new human-owned decision, or changes to decision records, merge
policy or its enforcement. An unresolved blocker or missing evidence still prevents
`APPROVE`.

## PR comment format

```markdown
## Review

**Verdict:** APPROVE | REQUEST_CHANGES | NEEDS_HUMAN_REVIEW
**Reviewed head:** `<SHA>`

### Intent
<2–3 sentences: problem, why, and intended behavior, with links to source of intent.>

### Findings
- **Blocker — `path/to/file:line`:** <failure mode and impact>. Passing proof: <specific
  correction or test/evidence required>.
- **Suggestion — `path/to/file:line`:** <non-blocking improvement>.
- None.

### Verification
- `<command or CI check>` — PASS/FAIL/NOT RUN; <result and link/log/SHA>.
- Functional proof: <happy path and relevant edge/failure test coverage; or why not
  applicable/feasible>.
- Documentation parity: <updated, not applicable, or gap>.

### Human review
<Required trigger and reason, or "No mandatory escalation trigger identified.">
```
