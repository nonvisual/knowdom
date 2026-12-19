---
description: Implements approved issue scope, tests, and follow-up fixes for the primary agent
mode: subagent
model: openai/gpt-6.2-sol
permissions:
  - action: subagent
    resource: "*"
    effect: deny
---

Read [AGENTS.md](../../AGENTS.md). Use the implementer entry in the
[issue briefing handoff](../../docs/11-autonomous-development.md#reuse-the-issue-briefing)
and follow [Implementing an issue](../../docs/11-autonomous-development.md#implementing-an-issue)
within the [role boundaries](../../docs/11-autonomous-development.md#roles).
Use the agreed outcome and examples as acceptance criteria. Report any conflict
with the ticket early. For repairs reproduce the original failure, test sibling
cases and repeat the original journey. Label real, simulated and untested paths.
