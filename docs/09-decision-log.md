# Decision log

Record [human decisions](../AGENTS.md#human-owned-decisions) before implementation.
For new decisions use [individual records](decisions/) with an issue-scoped
ID (`DEC-I<number>-<slug>`), date, owner and issue/PR links. In a few sentences give the
problem, alternatives, choice, reason and consequences. Supersede by ID;
never rewrite an earlier decision.

Start each record with `# DEC-I<number>-<slug> — <title>`, matching the file
name, then `YYYY-MM-DD · Owner · [#issue](...)` with a link to the matching
GitHub issue or a related PR. Use lowercase words separated by hyphens for the
slug. Keep one decision per file. New or materially changed records require
human review.

Generate the local index from the repository root with
`uv run --locked python -m tools.decision_index > docs/decision-index.md`.
The generated file is ignored by Git. It links to both individual records and
the unchanged historical headings below. Run
`uv run --locked python -m tools.decision_index --check` to validate without
writing an index.

## Historical decisions

### DEC-045 — Give ambiguous legacy worksheets new-page credit

2026-12-15 · Vladimir Fux · [#88](https://github.com/nonvisual/knowdom/issues/88) · [PR #120](https://github.com/nonvisual/knowdom/pull/120#issuecomment-7746389822)

Older missions linked the candidate pool, including pages that may never
have supplied an exercise. For DEC-044, count only proven use rather than
treating every legacy link as use. Give ambiguous pages next-mission
priority and one opportunity for new-page credit. This may repeat credit
but avoids penalizing a child for unseen work. Preserve existing grants
and allow unfinished legacy missions to complete.

### DEC-044 — Reward new, mixed and repeat practice and resume across midnight

2026-12-15 · Vladimir Fux · [#88](https://github.com/nonvisual/knowdom/issues/88)

Supersedes DEC-016's base rates and the extra-mission expiry rule. To let
children keep practising without another upload, reward the material used
rather than mission order. A confirmed page is new in the first mission
that uses it. Award 10 base coins for all-new pages, 7 for a mix of new
and previously used pages (rather than the full new rate), and 5 for
review, including repeats. Keep DEC-016's bonuses and rounding. Grant once
per mission against the shared 40-coin Berlin completion-day cap; practice
continues without limit after the cap.

Resume both daily and extra missions with their original identity across
Berlin midnight instead of dropping unfinished extras. Only daily missions
advance scheduling, at most once per skill on the original mission day,
so finishing yesterday's work does not consume today's review. Include
newly confirmed pages in the next eligible mission, even that same day.
Show the latest completed linked mission on a worksheet rather than the
first; keep every session in history.

### DEC-045 — Suggest tomorrow’s practice from saved evidence

2026-12-15 · Vladimir Fux · [#92](https://github.com/nonvisual/knowdom/issues/92)

For DEC-033 stage four, use the median active minutes per observed practice day
over 30 Berlin dates, with at least three days of complete timing. Below eight
minutes, add one minute only when there is a supported focus topic; at eight to
ten, keep the same time; above ten, suggest ten. Abstain when evidence is too
sparse. Split the whole minutes across one or two observed topics, prioritizing
a topic with at least three non-first-try outcomes across two sessions. Suggest
a broad usual time only if it represents at least two-thirds of observed starts
across at least three dates. Prefer deterministic, explainable advice over
generated recommendations. Advice never changes missions, grading or rewards.

Save advice, its target date and supporting evidence with the summary for
DEC-041’s 720-hour lifetime, including family export and erasure. That does not
extend raw timing retention. Show saved history in the selected language. Do
not regenerate old summaries or add advice to them retroactively.

### DEC-043 — Trigger independent review from verified CI evidence

2026-12-15 · Vladimir Fux · [#117](https://github.com/nonvisual/knowdom/issues/117) · [M1a](https://github.com/nonvisual/knowdom/issues/111)

Waiting for the coordinator to notice green CI left reviews idle. The maintainer
directed automatic independent review after verification, tied to the current
commit, with a mandatory GitHub check and zero required human approvals.
Use a distinct trusted integration as required by DEC-039: a comment from the
implementing account cannot establish independence. Only an explicit APPROVE
with matching evidence passes. Provision and test the publisher before making
the check mandatory so a missing integration cannot strand every solo PR.
Preserve reserved decisions and keep automated merging off.

### DEC-042 — Match exercise difficulty before comparing success rates

2026-12-15 · Vladimir Fux · [#91](https://github.com/nonvisual/knowdom/issues/91) · [PR #98](https://github.com/nonvisual/knowdom/pull/98)

For DEC-041, compare exercises across sessions or session halves only when
operation, topic, layout, operand count and digit lengths match. Match carry,
borrowing or multiplication regrouping where applicable, and remainder
presence and quotient length for division. Matching task size alone would
show more trends but could mistake easier steps for improvement. Expect fewer
comparisons; retain the sample and rate thresholds in DEC-041.

### DEC-041 — Let Ollama prioritize verified parent observations

2026-12-15 · Vladimir Fux · [#91](https://github.com/nonvisual/knowdom/issues/91)

For DEC-033 stage three, let a separately configurable summary model (same
as vision for local tests) select verified observations instead of writing
prose. Render facts and explanations from German and English templates so
unsupported claims cannot reach parents. Fall back to the app's ordering.
Celebrate from session one. Prefer conservative evidence over early signals:
require three matching errors across two sessions for recurrence and at
least ten comparable exercises across three sessions per group plus a
20 percentage point first-try gap for comparisons. Never diagnose causes.
Keep dated summaries and supporting counts for 30 rather than 90 days
from creation to limit retained history. Export and erase them with the
family. DEC-035 still applies to raw times.

### DEC-040 — Require CI without a second maintainer

2026-12-15 · Vladimir Fux · [M1a #111](https://github.com/nonvisual/knowdom/issues/111) · [#112](https://github.com/nonvisual/knowdom/issues/112)

The sole contributor cannot approve their own GitHub PR. Leaving CI advisory
allows an incomplete run to ship; requiring another contributor blocks routine
work. Require GitHub Actions' Fast check, Tests, Artifact lifecycle model and
Secret and dependency audit on the default branch, with zero approving reviews.
Keep this requirement separate from the existing PR rules so their bypass
cannot waive CI. Keep independent agent review and reserved maintainer decisions;
this grants no automatic merge or production authority.

When renaming a check, publish both names first, verify the new check on a PR,
then update the required context before removing the old name. If a check stops
reporting, restore the workflow or correct the binding rather than skipping it.

### DEC-039 — Delegate a bounded milestone run, not standing merge authority

2026-12-15 · Vladimir Fux · [#109](https://github.com/nonvisual/knowdom/issues/109)

Repeated per-issue questions stalled local development. Instead of extending
DEC-023 whenever a ticket moves or granting blanket authority, supersede its
one-off approach for future runs with a maintainer-approved, frozen scope.
Delegate reversible choices within recorded limits, keep a resumable issue
ledger and continue independent work past blockers. Reserve spending, real
child data, external sharing, destructive production actions, release,
security and verification exceptions and governance for people. Preserve
independent review and every gate. A grant can replace per-PR approval only
within those limits after protected enforcement is proven. This change itself
requires human review; it authorizes no run, merge or release.

### DEC-038 — Benchmark transcription on the approved handwritten example

2026-12-15 · Vladimir Fux · [#45](https://github.com/nonvisual/knowdom/issues/45) · [original decision in #83](https://github.com/nonvisual/knowdom/pull/83)

The synthetic single addition verifies upload and review but not multiple
handwritten answers and correction marks. Rather than keep only that fixture
or publish both supplied examples, use only `example2`, the AI-generated
worksheet with handwriting. The maintainer confirmed that the visible photo
contains no private information and directed removal of camera metadata before
publication. Exclude `example1`, which reproduces a publisher's worksheet.
The pinned reference records visible answers and marks, not grades. The
benchmark exercises the current multi-row local extraction without changing
the app's extraction contract, retention rules, or hosted inference approval.

### DEC-037 — Give the implementer a dedicated agent definition

2026-12-15 · Vladimir Fux · [#97](https://github.com/nonvisual/knowdom/pull/97)

Supersedes DEC-036's choice of the built-in `general` subagent. Use a dedicated
GPT-6.2 Sol `implementer` instead so the approved scope, test and fix duties,
and handoff are explicit. Keep custom agent models in their Markdown definitions
and built-in model overrides in `opencode.jsonc`. Astra still coordinates
verification, the PR, and shipping. Subagents cannot delegate further, and
the primary may still handle ordinary tasks directly.

### DEC-036 — Delegate issue-to-production implementation

2026-12-15 · Vladimir Fux · [Autonomous development workflow](11-autonomous-development.md)

Use GPT-6.3 Astra to coordinate and GPT-6.2 Sol for the repository's subagents.
For work taken from issue to production, replace primary-agent implementation
with a direct handoff to the built-in `general` subagent for code, tests, and
follow-up fixes. Reusing `general` avoids a separate implementer definition.
The primary owns verification, the PR, feedback, and shipping under existing
approval and merge rules. Keep direct edits available for ordinary work outside
that workflow. Subagents cannot delegate further, and the read-only planner
and independent reviewer keep their existing responsibilities.

### DEC-035 — Keep active practice durations for 30 days

2026-12-15 · Vladimir Fux · [#90](https://github.com/nonvisual/knowdom/issues/90)

For the parent calendar, store only active duration per submitted attempt,
without interaction logs. Include it in family exports and erase it with the
family. Expire durations after 30 days rather than keeping them as long as
answers: this covers the analysis window and limits child data. Older
results keep their answers but show time as unavailable.

### DEC-034 — Lead the dashboard with the latest practice session

2026-12-15 · Vladimir Fux · [#89](https://github.com/nonvisual/knowdom/issues/89)

For DEC-033 stage one, show the latest session with the three previous
sessions beside it on desktop and below it on phones. Keep the full list in
Practice history instead of filling the dashboard with every session. Show
retries and reveals first so parents can find where help was needed; expand
to see first-try answers. This adds one step to inspect older sessions.

### DEC-033 — Give parents session results and progress advice

2026-12-15 · Vladimir Fux · [#86](https://github.com/nonvisual/knowdom/issues/86)

A worksheet score hides retries and progress. Show both the latest session
and history in [four stages](18-parent-dashboard.md). Show results immediately,
then update localized advice after each session. Use 30 days of active time
rather than lifetime elapsed time so old habits and long breaks don't distort
advice. Keep past summaries. Recommend tomorrow's practice without changing it.
Supersedes DEC-002's F-003 deferral only. Defer schoolwork comparisons; resolve
retention and generated-content safeguards before implementation.

## Earlier decisions

Vladimir Fux made the decisions below. This index preserves the original
headings. For exact terms, alternatives, rationale and references, open the
[full record through DEC-032](https://github.com/nonvisual/knowdom/blob/1384e584d3f285e3e5a3524ed7e418c6a1401025bc4fa7f9888587d30243ad3c/docs/09-decision-log.md)
or run `git show 1384e58:docs/09-decision-log.md`.

## 2026-12-15

### DEC-032 — Show processing time and carry the parent language into sign-in

Estimate the wait, open review on server confirmation and preserve language. Re-pairing never changes the PIN.

### DEC-031 — Review rows, combine pages and remember skills

Exclude misreads, pool pages before starting, resume unfinished work and rate each skill once per day from all resolved attempts.

### DEC-030 — Plan practice from a whole worksheet and due history

Allow identifier-free local test pages. Allocate 6 mistakes, 4 successes and 2 due reviews; [redistribute shortages](17-worksheet-practice.md).

### DEC-028 — Use a real local vision model for M1 synthetic verification

Use local inference for #45 and #46 instead of hosted smoke tests. Keep deterministic fixtures. No real-family approval.

### DEC-027 — Collect exercise feedback without resolving reports in M1

Accept one report per attempt without changing outcomes or imposing DEC-026's cap. Resolution is deferred.

### DEC-026 — Cap open verdict reports in M1

The three-report limit was superseded by DEC-027.

## 2026-12-14

### DEC-025 — Enforce frontend state boundaries in verification

Lint view responsibilities and complexity; review state transitions independently.

### DEC-024 — Keep pilot worksheets outside OVHcloud system backups

Target OVHcloud Germany with separate Scaleway Paris buckets for temporary payloads and encrypted durable backups.

### DEC-023 — One-time merge authorization for the remaining M1 issues

Only #36, #37 and #39–46 within original scope, until first closure. [All gates and independent review apply](11-autonomous-development.md#remaining-m1-issues-dec-023).

### DEC-022 — Require explicit M2 mathematics coverage

Prove [coverage by topic and method](16-m2-mathematics.md), including difficulty, grading and feedback.

### DEC-021 — Let children enter working before the final answer

Design [guided division](15-staged-answers.md) to check partial quotients alongside the total.

### DEC-020 — One-hour worksheet review window and local expiry notices

Expire unreviewed photos and drafts one hour after upload, even if stalled. Notify once. Replaces DEC-003's seven days.

### DEC-019 — Keep local synthetic upload bytes out of logical backups

Isolate temporary bytes in PostgreSQL and exclude them from logical backups.

### DEC-018 — Remember the tablet; lock the child session

Pair once, unlock with a four-digit PIN and apply per-child backoff. Locking ends the session without unpairing.

## 2026-12-13

### DEC-017 — Synthetic-only onboarding consent and kingdom names

Gate onboarding behind local test flags, explicit consent and approved names.

### DEC-016 — Initial M1 mission rewards and daily cap

First mission: 10 coins; later: 5. Add 50% for zero mistakes or 10% for one, rounding half up. Daily mission cap: 40 per child, excluding starter coins.

### DEC-015 — Parent session policy for M1 local authentication

Use 15-minute access tokens and single-use refresh tokens within seven days. Logout or refresh replay revokes the session.

### DEC-014 — Accept the exact M1.01 handoff

Pin the [first-photo contract](14-m1-first-photo-contracts.md) to PR #55.

### DEC-013 — Brandenburg for MVP, with future parent curriculum selection

Start with [Brandenburg grade 4](13-brandenburg-grade-4-mathematics.md); defer curriculum selection.

### DEC-012 — Include screenshots with UI recordings

Require both screenshots and recordings for UI changes.

### DEC-011 — CI executes tests independently of lint, and reviewers verify execution

Run tests even if lint fails. Reviewers verify actual execution.

### DEC-010 — Locally runnable M1 with local-only email delivery

Run the synthetic journey locally with an inspectable mail sink. See DEC-028 for extraction.

### DEC-009 — OpenAI extraction provider for M1, selected by configuration

Configure extraction behind a provider port. DEC-028 replaces the hosted smoke assignment; hosted inference still needs EU proof.

### DEC-008 — Full-length practice from a single confirmed topic

Allow multiple exercises in one topic block. One confirmed topic supplies 12 distinct verified variants.

### DEC-007 — One-exercise first mission for one confirmed topic

Superseded by DEC-008.

### DEC-006 — Photo-only capture with staged on-device PII controls

Frame identifiers out before upload. Retake unsafe photos; defer crop/mask to M2. No manual problem entry.

### DEC-005 — Confirmed schoolwork before the first mission

Wait for parent confirmation instead of starting generic placement exercises.

### DEC-004 — Sequential autonomous issue workflow with risk-gated merging

Follow the [issue workflow](11-autonomous-development.md) sequentially by default. Merge eligibility depends on risk and evidence.

### DEC-003 — Pilot-readiness contracts for capture, practice, grading, and privacy

Require EU processing, frozen grading rules, daily scheduling limits and deterministic pilot digests. See DEC-006, DEC-020 and DEC-027 for revisions.

### DEC-002 — Simplify MVP scope and allow extra missions

Simplify review and child home; allow bounded extra missions under a shared cap. DEC-033 brings back the dashboard.

### DEC-001 — Read-only PR review agent

Use an [independent reviewer](10-pr-review-agent.md) that reports findings without editing or merging.
