# Autonomous Issue Development

This is the issue-to-PR procedure for agents. Keep this document out of the default
prompt unless a task involves issue planning, implementation, review, or merging; the
repository entry point is [AGENTS.md](../AGENTS.md).

## Operating principles

- One issue and one reviewable PR at a time by default. Parallelize only after interfaces
  are stable and tasks are independently implementable and verifiable.
- The implementer is not the sole judge of correctness. Prefer deterministic checks;
  use the read-only reviewer for intent, scope, and risks automation cannot fully assess.
- Keep PRs small, focused, and traceable to an issue and feature ID where applicable.
- Agent confidence, summaries, and green-looking prose are not evidence. Use test output,
  CI results for the reviewed SHA, and required artifacts.
- Stop for human input when acceptance criteria are materially ambiguous or a
  human-owned decision has not been explicitly made and recorded.

## Roles

| Role | Responsibility | Must not |
| --- | --- | --- |
| Issue planner | Clarify intent, acceptance criteria, risk/tier, implementation outline, and proof plan. The configuration is [`.opencode/agents/issue-planner.md`](../.opencode/agents/issue-planner.md). | Edit source, decide human-owned matters, or turn ambiguity into an assumption. |
| Implementer | Make the approved, minimal change; add regression/behavior tests; run required checks; prepare the PR and evidence. Usually the primary coding agent, not a second specialized agent. | Treat its own tests or review as independent approval; expand scope without approval. |
| Deterministic verification | Run repository gates, tests, and applicable exercise/E2E/TLC checks against the PR head. | Be replaced by an agent’s assertion that checks passed. |
| Independent reviewer | Follow [the review contract](10-pr-review-agent.md); inspect intent, diff, proof, and risks independently; post one complete verdict. | Edit, commit, push, merge, or silently repair the implementation. |
| UI verification agent | For UI changes, drive the changed flow with synthetic fixtures and record the required evidence described in [the charter](05-verification-charter.md). | Use real child data, credentials, or personal information. |

Use the planner when an issue is being taken into implementation, not for routine code
edits whose scope and acceptance criteria are already explicit. The reviewer remains
mandatory where the merge tier requires it. Do not add a separate implementer agent just
to duplicate the primary coding agent.

## Issue-to-PR procedure

1. **Read context.** Read the complete issue and relevant feature map, product/design
   documents, statechart, decisions, and local instructions. Identify the feature ID(s).
2. **Plan before coding.** The planner returns:
   - a concise statement of user problem and intended behavior;
   - acceptance criteria, or explicit gaps/questions;
   - affected modules and trust boundaries;
   - a minimal implementation sequence;
   - tests, verification commands, and required artifacts mapped to criteria;
   - a preliminary risk tier and any human-escalation trigger.
3. **Resolve decision ownership.** Agents may investigate and recommend options. An
   authorized human must explicitly decide material product, architecture, scope,
   safety/privacy/legal, security, verification, grading/economy, or other high-impact
   choices. Record the decision in [the decision log](09-decision-log.md) before
   implementation. If approval is absent, stop rather than implementing a proposal.
4. **Implement narrowly.** Keep to the issue and approved plan. Add or update tests in
   the same PR as functional changes. Do not weaken verification gates. If new evidence
   changes scope or reveals a new human decision, pause and seek direction.
5. **Verify.** Run the required `knowdom` commands from [AGENTS.md](../AGENTS.md), plus
   relevant targeted checks. Include UI recordings, TLC output, schema round-trip proof,
   Hypothesis seeds/coverage, or LLM injection-corpus results when applicable. Report
   failures and unavailable checks honestly.
6. **Prepare the PR.** Link the issue; state the feature ID, intent, scope, acceptance
   criteria, criterion-to-test/evidence mapping, risk tier, commands/results, and tested
   head SHA. Keep unrelated changes out.
7. **Review independently.** The reviewer checks intent against the issue and design,
   tests counterfactually where practical, and inspects actual CI evidence for the
   reviewed SHA. Blockers return to the implementer. Any head change invalidates review
   and verification evidence that no longer applies.
8. **Merge by tier.** The tier is derived mechanically from changed paths, size, and
   required proof—not labels, PR text, or agent-selected classifications. Merge only
   when all applicable checks and approvals are satisfied.

## Merge and escalation policy

Use the tiers and path lists in [the verification charter](05-verification-charter.md):

- **Tier 1:** Eligible for automatic merge only after all required deterministic checks,
  required proof, and an independent reviewer `APPROVE` pass on the current head SHA.
- **Tier 2:** Human review of the required CI artifacts before merge.
- **Tier 3:** Human approval is mandatory. Agents may prepare the change and evidence but
  may not merge it autonomously.

Fail closed if tier classification, reviewer status, check freshness, or merge eligibility
cannot be established. A PR comment is not itself a GitHub required status check. Tier 1
auto-merge is not operational until repository settings/automation enforce the reviewer
verdict and required checks, protect the target branch against bypass, and revalidate
requirements at merge (preferably through the merge queue). This document does not claim
those settings are already configured.

Human review is also required for any escalation in the reviewer contract, any material
decision-log change, and any issue whose intent or acceptance criteria cannot be
assessed reliably. Never auto-merge a PR that changes the merge policy or its enforcement.

## References and rationale

This process follows the repo's verification-first contract and adopts practices that
scale well to agentic changes: bounded tasks, small reviewable diffs, proof mapped to
acceptance criteria, independent review, and protected-branch checks. Progressive
disclosure keeps detailed workflow guidance out of unrelated task context.

- [OpenAI Codex best practices](https://developers.openai.com/codex/learn/best-practices)
- [OpenAI Codex AGENTS.md guidance](https://developers.openai.com/codex/agent-configuration/agents-md)
- [GitHub: automatically merging a pull request](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/incorporating-changes-from-a-pull-request/automatically-merging-a-pull-request)
- [GitHub: managing a merge queue](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)
- [Google Engineering Practices: small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html)
