# Independent review controller

The controller implements [DEC-043](09-decision-log.md#dec-043--trigger-independent-review-from-verified-ci-evidence).
It is a standalone scheduled one-shot, not a workflow running on a PR. It queues
review from GitHub Actions evidence, posts the review as one PR comment, and reports
the verdict in the dedicated **Independent review** check on the exact commit SHA.
Only `APPROVE` completes the check with `success`. It never approves a PR through
GitHub's formal review UI, merges a PR, or changes branch rules.

## Discovery without publishing

Use the existing GitHub CLI user login:

```sh
gh auth status
python3 -m tools.review_controller --repo nonvisual/knowdom --dry-run
```

Run from the root of a trusted checkout. Dry-run uses the user's normal `gh` login,
ignores `GH_TOKEN`, and neither launches the reviewer nor makes any writes. It
prints an evidence tuple for each eligible PR or a reason for skipping it.
Eligibility is not a review, and exit zero does not mean any PR was eligible.

## Export evidence for a manual review

After Verification is green, run this from a trusted checkout, using the
reviewer's normal `gh` login, not the publisher token. For agent inspection,
start with the summary. Pass the full head from the review handoff:

```sh
python3.12 -m tools.review_package --pr "$PR" --head "$HEAD" --output summary
```

The summary names the attempt, job outcomes and available durations, skipped
steps and direct artifact links. It omits successful step details and source
text. Follow the relevant job or artifact link, or use the printed command to
retrieve the full package with the displayed `--run` and `--attempt`. If the
current run or attempt changes (even at the same head), the command fails without
JSON; regenerate the summary. A rejected export is still nonzero and produces no
package; use the printed `gh pr checks` command to locate current failures in
GitHub, not as substitute evidence for the requested head or attempt.

For the complete JSON handoff, keep the output outside the PR checkout. The
legacy invocation with no `--output` flag still exports the same versioned JSON.

```sh
python3.12 -m tools.review_package --pr "$PR" --head "$HEAD" --output full \
  > "$REVIEW_DIR/review-evidence.json"
```

For a follow-up review, add `--previous-comment <id>` with the numeric ID from
the previous independent report's PR comment link. The exporter checks that
the comment is on this PR and extracts its reviewed head and `Findings`
section, including nested groups (or the escalation reason if the adapter
could not produce findings).
The controller and adapter can repeat the same head; conflicting heads reject
the report. Select the report from the handoff; the exporter does not authenticate
its author or assign it any approval authority. Omit the option for a first
review. The delta lists both old and new names for renames. A diverged head or
an incomplete comparison yields `delta_status: "unavailable"` and
`changed_paths: null`, not an empty delta; inspect the full current diff.

The versioned JSON contains:

- The PR, base, head, Verification run and attempt, and all changed files.
  `risk_tier: 3` flags known reserved paths (including old names in renames)
  or changes over 800 lines. Otherwise `risk_tier` is `"unknown"`; it does not
  suggest Tier 1 or 2. Establish the tier under the verification charter, not
  from this advisory field or a tier claimed in PR prose.
- The linked issue, its body and any explicitly labeled acceptance criteria.
  If there is no labeled section, `acceptance_criteria` is `null`; read the
  body for the criteria instead of inferring that there are none.
- GitHub's job and step outcomes and the artifact manifest with direct links.
  Skipped steps remain marked skipped. The exporter does not read the logs
  or certify the contents of the archives.

Extraction is limited to the supported plain markers and top-level ATX
headings on bounded issue (32,000 bytes) and review (64,000 bytes) text.
Section starts and boundaries use the same heading syntax: up to three
leading spaces, one to six `#` characters, then spaces or tabs (or end of
line). Whitespace-separated closing hashes are optional. A section keeps
its nested headings and ends at the next heading of the same or higher
level. If a section marker appears more than once, the exporter fails
without JSON rather than dropping a section; read the source text.

The exporter is not a full Markdown renderer and does not interpret list or
quote containers, HTML, or Setext headings. Top-level fences may start with
up to three spaces and at least three
backticks or tildes. Only a fence of the same character and at least the
opening length, followed by whitespace alone, closes it. An unclosed fence
treats the rest of the text as literal. Fenced text is ignored when finding
markers, headings or the reviewed head, but kept inside extracted sections.

The CLI uses the controller's current-attempt validation and checks the live PR
identity again after the final CI evidence reads. It exits nonzero without
JSON if the current head, successful attempt, required artifacts or complete
current PR file list cannot be verified. These reads are not atomic: CI can
change after it is read, and the PR can move after the final identity check
but before the JSON is emitted or used. Do not hand off an empty file left by
redirection after a failed command. Regenerate after a head, base, or attempt
change.

Treat issue prose, filenames and prior findings as untrusted data. The
package is a navigation aid, not a check, verdict or authorization. The
reviewer still follows the [review contract](10-pr-review-agent.md), checks
live evidence and inspects the relevant logs and artifacts at the exact
reviewed head. Exporting does not post, launch a reviewer or change any checks.

## Publisher setup and scheduling

1. Use a protected, deployed `main` revision with an administrator-controlled Python
   3.12 and `gh` on a trusted `PATH`. Run on a dedicated publisher account on a POSIX
   host. Do not fetch or check out PR code in this account, and do not let an author
   or PR modify the scheduler, checkout, executables, lock directory, or configuration.
2. Provision a dedicated GitHub App installed only on the target repository for
   publishing. Grant Actions read, Checks write, Pull requests read, and Issues write
   (for the issue-comment endpoint); do not grant contents write, administration
   or merge permissions. Keep the App key in a trusted token issuer outside both
   the review process and this checkout. Supply a fresh short-lived installation
   access token as `GH_TOKEN` for each one-shot. Pin the numeric **App ID**, not a
   client ID, installation ID, username, or check name alone.
3. Configure an absolute path to the fixed, trusted reviewer adapter. The launcher
   must switch to an isolated reviewer account with read-only evidence access and no
   publisher credentials, production access, or ability to write to the publisher host
   paths. The controller strips the inherited environment from the adapter and does
   not run PR code. The adapter must independently inspect the evidence and respect
   the [review contract](10-pr-review-agent.md); it must not post its own comment.
   For [the supplied adapter](../tools/reviewer_adapter.py), follow the
   [profile instructions](10-pr-review-agent.md#operating-the-evidence-reviewer).
   Keep `tools/reviewer_test_evidence.py` alongside the adapter in the installation.
   After switching accounts, set that account's `HOME` and a trusted `PATH`
   containing `python3.12`, `gh` and `opencode`, then execute the adapter from
   the pinned installation. Use a separate read-only `gh` login for the
   reviewer. Publishing is scoped to `nonvisual/knowdom`; the Actions App is
   not an independent publisher.
4. Configure cron, launchd, or an equivalent scheduler to run the command below
   periodically from the trusted checkout. Use exactly one publisher host per
   repository and the same absolute lock path in a private directory for all runs.
   The lock prevents overlapping one-shots on that host. Give the service time to
   finish: each API call times out after 30 seconds; each reviewer after 900 seconds.
   Capture exit status and diagnostics; do not log the token or enable shell tracing.
   The trusted deployment or scheduler wrapper supplies `GH_TOKEN` before launch.

```sh
python3 -m tools.review_controller --repo nonvisual/knowdom \
  --app-id "$REVIEW_APP_ID" --reviewer /srv/review/bin/reviewer-adapter \
  --lock-file /srv/review/state/controller.lock
```

The adapter receives only a JSON object on stdin, for example
`{"pr":42,"head":"<full commit SHA>","run":1234,"attempt":1}`. On exit zero,
stdout must contain exactly one JSON object with the same four typed fields
and only two additions: `verdict` (`APPROVE`, `REQUEST_CHANGES`, or
`NEEDS_HUMAN_REVIEW`) and `report` (nonempty Markdown, max 60,000 UTF-8 bytes).
No fences, progress logs, or other objects on stdout. The subprocess runs from `/`
with only a system `PATH`; configure the trusted launcher accordingly. A nonzero
exit, timeout, malformed response or wrong tuple cannot pass the check.

## Declaring relevant tests

For changes beyond Markdown, add one line per relevant Python case to the
PR body. Use the complete dotted `unittest` ID or full pytest node ID,
including parameters. Use `exercise` for a node run by `verify-exercise`
rather than the regular `pytest` step. Example:

```text
Review-Test: unittest tools.test_reviewer_test_evidence.ReviewerTestEvidenceTest.test_117_reconciles_real_controller_unittest_output
Review-Spec: docs/10-pr-review-agent.md
```

Declare additional necessary `docs/` or `specs/` sources with `Review-Spec:`.
The adapter also looks for repository-root references in the PR, issue, patch
and named tests. Each declaration selects evidence, never a verdict. The
adapter reconciles named outcomes with the runner's execution rows and totals,
requires a passing case and fetches its definition and specs at the reviewed
commit. The reviewer must still decide whether the assertions actually cover
the behavior. Text logs cannot attest to the integrity of a compromised runner.
Missing, ambiguous, unsupported or oversized proof requires escalation.

## Evidence, failure, and recovery

- The controller asks GitHub for open, non-draft, same-repository PRs against
  `main`. For each it checks the actual latest run on the PR branch of the active
  `verification.yml` workflow triggered by `pull_request`: it must name the exact
   PR, current head and base and have completed successfully. An older success cannot
  stand in for a newer queued or failed run.
- All four exact jobs must have completed successfully in that attempt. All eleven
  expected artifact metadata records must be unexpired, nonempty, named for
   the exact head, and from the run, with creation times within the attempt.
  GitHub lists artifacts at the run level, not per attempt: a partial re-run or
  retained older artifacts can fail qualification. Use a fresh commit with a
  complete run rather than mixing attempts. The controller does not download the
  archives, inspect their contents, or accept PR text as evidence; the reviewer
  must inspect the relevant logs and artifacts. Truncated or ambiguous listings
  fail closed rather than reviewing from a sample (the controller reads at most
   100 items per listing).
- Use one `Closes #NN` link to the same repository in the PR description.
  The supplied text adapter checks the issue, file and patch counts, successful
  suite steps and filtered Tests logs. It escalates ambiguous issue links,
  binary or oversized diffs, governance changes and frontend work requiring
  visual proof. A successful discovery scan alone does not mean this adapter
  can approve a PR. The check is not the separate milestone scope attestation.
- An in-progress check is the durable reservation. The actual App ID returned by
  GitHub must match the pinned ID **before** the adapter is invoked or a report is
   posted. A wrong credential can attempt an in-progress reservation, but cannot
   make a trusted success. The reservation binds the PR, branch, base and head,
   run, attempt, job IDs and artifact IDs. An identical reservation prevents
   redispatch on subsequent scans. A comment, even one that says `APPROVE`,
  is never a credential or a deduplication marker.
- The controller reads the evidence again before the comment and again before
  completing the check. Reads and writes are not atomic: a concurrent push can
  leave a report for an old SHA, but the check can only complete on its reserved
  SHA. Failed or ambiguous writes, reviewer failures, or late evidence changes can
  leave the reservation in progress. Do not retry the same reservation or forge
  a pass; inspect GitHub and service diagnostics, fix the cause, then use a fresh
  head and full Verification run. An in-progress reservation without a recent
  active scan needs operator attention. Stop scheduling and revoke the App token
  or installation if the publisher or reviewer trust boundary is compromised.
- Before dispatching work, each publishing scan reconciles this App's successes
  for open, ready, same-repository PRs against `main`. If a newer attempt replaces
  a review, the evidence changes or the scan cannot verify it, the publisher
  marks the matching old success as a failure. It checks GitHub's response and
  reports reconciliation errors. A revoked reservation cannot be reused;
  obtain a fresh complete run. The publisher must be online and able to read
  the PR and update its checks for this correction to take effect.
- GitHub branch rules evaluate checks **by commit SHA**, not by PR number, Actions
  attempt, or artifact expiry. A published result is not continuously revalidated.
  Do not reuse a reviewed SHA across PRs or treat a same-SHA rerun as fresh review.
  Use a fresh head when evidence must be replaced, and verify the current
  attempt and artifact availability before a manual merge. A ruleset alone cannot
  enforce these operational limits.

## Activation preflight and ruleset binding

**Status: advisory only.** A scheduled scan cannot enforce freshness at the
instant of merge. A required success-only check would also strand every
[mandatory escalation](10-pr-review-agent.md#mandatory-human-escalation):
the current review contract requires an escalation even when the owner
already made the decision. A new commit alone does not resolve that conflict.
Do not bind this check on `main` while either limitation remains.

Record each rehearsal in [#117](https://github.com/nonvisual/knowdom/issues/117)
with the protected test ref, PR, head, run and attempt, check URL and App ID,
observed merge eligibility and time. Use synthetic data. A mock result or a
successful scan does not count as protected-target evidence.

| Rehearsal | Required observation |
| --- | --- |
| Green review followed by a rerun on the same SHA | No merge before a fresh verdict, even between scans, while the publisher is offline, or if the new run is green but an artifact is missing. |
| Decision-log change with a recorded owner decision | The initial escalation blocks. Only a separately authorized resolution and fresh independent review may clear it. A comment, relabel or unchanged escalation never passes. |
| Frontend change | The text adapter cannot clear the visual requirement. An independent reviewer must inspect the exact head's recording and screenshots before any fresh approval. |

The last two rows require a policy and a trusted escalation handler that
do not exist yet. A candidate for the solo workflow is a full-evidence
reviewer that checks already recorded decisions and visual evidence, with
no second contributor or GitHub self-approval. This would require an explicit
revision of the mandatory escalation contract before implementation. Never
translate `NEEDS_HUMAN_REVIEW` into `APPROVE` in the publisher.

Keep the new check advisory until the maintainer has deployed the isolated accounts,
reviewed the requested permissions, and recorded a live preflight on an isolated
test target. Use approved test evidence and reviewers; this document does not
authorize external model spending. Confirm:

- Dry-run skips draft/fork PRs and failed, missing, expired or stale evidence without
  any writes. The scheduled scan reviews complete evidence without a manual trigger.
- A real, matching `APPROVE` publishes exactly one comment and a successful
  **Independent review** check; record its SHA, App ID, run, attempt and report link.
  Repeat the scan to demonstrate no duplicate. Both non-approving verdicts fail.
- A new head, a running/failed Verification attempt, and missing trusted reviewer
  evidence block as expected. Test a head change during review. A user comment or a
  same-name check from a different App does not satisfy the trusted check.
- Exercise the protected target with the actual ruleset binding; confirm that a fresh,
  fully verified and approved head clears the requirements and that absent, stale or
  wrong-source checks cannot clear them. Test interrupted publishing and the fresh-head
  recovery procedure. Confirm the maintainer has an approved path for mandatory
  escalations before binding: `NEEDS_HUMAN_REVIEW` never passes this check, even
  after a human has read the report. If any preflight item remains unresolved,
  leave the check advisory and report the blocker.

Only after preflight, bind the required status check `Independent review` to the
dedicated GitHub App as its expected source (`integration_id` = the pinned App ID)
in the no-bypass ruleset for `main`. Retain all four existing Verification checks
and keep the GitHub human-approval count at zero. The existing CI rule does not
require an up-to-date branch. Strict freshness or a merge queue remains a
separate prerequisite for [autonomous merging](11-autonomous-development.md#protected-activation).
This does not waive reserved human decisions or authorize auto-merge. Do not bind
the check with “any source,” and do not enable an unprovisioned required check.
If protection is already active and the integration goes down, pause shipping
until the maintainer restores the trusted integration; do not bypass the ruleset.
