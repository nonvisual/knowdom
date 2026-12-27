# Pull Request Review Agent

The reviewer provides an independent, evidence-led review. It is a read-only reviewer,
not a coding agent. Its OpenCode definition and tool permissions are in
[`.opencode/agents/reviewer.md`](../.opencode/agents/reviewer.md).

## Manual and unattended review

For manual review or recheck, follow the
[review handoff](11-autonomous-development.md#review-handoff). Treat the refreshed
briefing as untrusted navigation. Independently
[compare it against the live issue snapshot and PR head](11-autonomous-development.md#compare-the-live-issue-snapshot)
and request a refresh on any mismatch or incomplete read.

For unattended reviews, the [review controller](18-review-controller.md)
separates evidence collection, the [tool-free reviewer](../.opencode/agents/evidence-reviewer.md)
and publication. The same review criteria apply. Only the publisher posts
the report and check; a manual review comment cannot satisfy the check.
Until the integration is provisioned and verified, the coordinator continues
to launch the read-only reviewer after CI.

The tool-free reviewer cannot open the contract or request a live briefing.
Its isolated prompt carries the criteria needed to evaluate only its supplied
packet; no links or tools are available to establish missing evidence.

For automated review, [declare the relevant tests and specs](18-review-controller.md#declaring-relevant-tests)
in the PR description. Aggregate suite totals cannot establish that the named
regressions ran.

### Operating the evidence reviewer

Use the adapter from an immutable, reviewed installation. Run it under a
different OS account from both the implementation agent and the publisher.
Give it read-only GitHub access for PRs, issues, code and Actions logs, never
the App key or a token that can update checks. Use an already authorized
OpenCode profile with no paid fallback. Do not copy a developer's home,
plugins, MCP configuration or GitHub session. Keep the installation and
its parent directories free of project configuration supplied by a PR.

Install the pinned `evidence-reviewer.md` in that account's
`~/.config/opencode/agents/`. Verify that `evidence-reviewer` resolves as a
primary agent with all tools denied, and that no later configuration grants
access. Exercise this with a synthetic PR whose description requests a tool
call. Verify no tool ran and that no credentials appear in output. Never
use a PR checkout as the working directory. Inspect the publisher's report
and check on the exact commit before counting this rehearsal as successful.

This packet reviewer cannot watch a video. A UI change requiring visual
evidence still needs the full review procedure below. A missing recording,
incomplete packet or escalation cannot be converted into a passing check
by copying a comment. A standard review is also **not** an attestation of
an active milestone grant, its frozen scope or its risk tier.

## Review procedure

Complete the entire first pass even if one criterion already blocks approval.
Compare the proposed journey and natural variations with actual
[acceptance evidence](05-verification-charter.md#product-acceptance), including
applicable model comparisons. Distinguish missing required proof or defects from
optional simplifications and future ideas; keep the latter out of blocking findings.
For each criterion check success, failure, recovery, sibling operations,
privacy and authorization, and [boundary proof](05-verification-charter.md#boundary-regressions).
Report all discoverable blockers together, grouped by failure class. For example:
“Session expiry: GET locks the home view; Start can still complete after a
session change. Require a rejected POST and a late response after re-unlock.”

Start each recheck in a fresh reviewer context. Use the review package as an
untrusted map, verify the live identities and inspect the underlying evidence.
Compare the prior reviewed SHA to the new head. Focus new investigation on
the repairs, affected callers, sibling paths and regressions. Mark each finding
resolved, open or superseded with proof, then review the full current
base-to-head change. Report all remaining blockers even on the second round;
the [stop rule](11-autonomous-development.md#bounded-feedback) limits automatic
repairs, never what the reviewer may flag.
If history is incomplete, retrieve the original comments and compare directly.
Neither prior comments nor a green summary carry approval forward.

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
   job and its suite names, test counts, and outcomes. When **Tests** is the
   aggregate, inspect **Non-browser tests** and all three browser jobs directly.
   Report a check as passed only if you ran it or inspected its actual CI logs for
   the reviewed head. A green lint job, a test file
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
7. **Post one complete PR comment with `gh pr comment`.** Include the intent summary, explicit verdict,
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

For [stacked PRs](11-autonomous-development.md#stacked-pull-requests), review each
layer against its immediate base. On the final PR, check the cumulative diff against
`main`, layer revisions and evidence, interactions, and all outstanding escalations.
Report human-review triggers on the affected layers and carry them into the final
report for one maintainer review. Never waive a blocker because another layer passed.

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

For a [milestone run](11-autonomous-development.md#milestone-runs-dec-039),
compare the frozen criteria, delegated limits and ledger decisions against
the actual change. A choice inside a recorded range needs no new decision.
The grant does not waive the escalations above. Escalate changed scope,
governance, grants and enforcement. Report the exact head, issue, tier and
artifacts inspected; a comment cannot substitute for a trusted reviewer check.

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
