# Milestone eligibility (#109)

This opt-in evaluator **does not authorize a run, change any repository settings,
publish a head status, or merge**. `grants.json` is intentionally empty; an empty
manifest fails a requested evaluation. Ordinary PRs do not request evaluation.
The existing Verification workflow is unchanged.

The eligibility workflow runs trusted `main` files only (`pull_request_target`, event base SHA,
pinned checkout, no persisted credentials), with the built-in read-only token and
no configured secrets. It fetches live PR, issue, ref, Actions and check-run
evidence. Forks, drafts, stale events, conflicts, unavailable or ambiguous
evidence and unknown changes are ineligible. It never uses PR text, labels or
comments as proof of approval or authorization.

## Grant and reviewer interfaces

Only a maintainer-reviewed change on the protected base may populate the manifest.
Use `{"grants":[...]}` with entries in this format (illustrative values only):

```json
{
  "grant": "trial-2026-12",
  "milestone_id": 123,
  "frozen_at": "2026-12-15T12:00:00Z",
  "expires_at": "2026-12-31T12:00:00Z",
  "review_app_id": 456,
  "allowed_tiers": [1, 2],
  "issues": [
    {"id": 789, "number": 123, "digest": "<64 lowercase hexadecimal characters>"}
  ]
}
```

`milestone_id` and issue `id` are the numeric REST IDs, not their displayed
numbers. The issue's GitHub closing relationship must be unique, same repository,
and in the frozen grant. The issue and milestone must still be open. Any recorded
closure or reopening blocks eligibility even if the issue is open today.

Record `frozen_at` in UTC at the start of capturing the issue snapshot; commit
that time and the snapshot together for maintainer review. Do not advance it to
recover revoked authority. The issue must already exist and have evidence of
assignment to the milestone before that instant. An issue body edit (GitHub
GraphQL `lastEditedAt`) or title rename, milestone removal or assignment (REST
issue events) at or after `frozen_at` revokes eligibility even if reverted.
The same second counts as ambiguous and blocks. Missing or inconsistent
evidence also blocks. The clock recorded in the manifest is trusted because it
is reviewed on the protected base, not supplied by the implementation PR.

Generate the digest from the live REST title and body exactly, including
whitespace and the distinction between `null` and the empty string:

```sh
gh api repos/OWNER/REPO/issues/123 |
  python3 -c 'import hashlib,json,sys; i=json.load(sys.stdin); print(hashlib.sha256(json.dumps([i["title"],i["body"]],ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest())'
```

The classifier checks both sides of renames over the immutable base-to-head
comparison. It admits only these exact paths:

| Tier | Path | Why included |
| --- | --- | --- |
| 1 | `frontend/src/features/bootstrap/Bootstrap.tsx` | Renders a localized bootstrap heading; no account or photo flow |
| 1 | `frontend/src/features/bootstrap/Bootstrap.test.tsx` | Tests the bootstrap heading and locale handling, not a verification gate |
| 2 | `frontend/src/features/mission/NumericRunner.css` | Local mission layout and animation; not the runner or transition logic |

Directories and file extensions do not confer eligibility. Backend files,
credential handling, photo consent, image/EXIF processing, upload transport,
auth/privacy/security paths, governance, and verification files are outside
the list, as are all new paths. Adding a path to the list requires human review.
The list is not permission to introduce reserved behavior into a listed file;
the independent reviewer must still check the actual diff.
Diffs above 800 lines remain human-owned.
Tier 1 requires fewer than 300 changed lines and an added or
updated test. Unclassifiable larger changes to otherwise Tier 1 paths go to a
human rather than being assumed to be Tier 2 refactors. Tier 2 waits 30 minutes
from the pinned review's completion, which must follow successful verification.
There is no Tier 3 grant.

Install a dedicated independent GitHub App that the implementation identity
cannot operate, administer, mint tokens for, or impersonate. Pin its numeric App
ID in the reviewed grant (not a user, identity name or comment). The reviewer
must complete the repository review contract, inspect the required CI artifacts,
and verify that the diff fits the frozen scope without additional reserved
decisions. Its integration must create a unique Checks API check run named
`Milestone independent review` on the PR head with conclusion `success`.
`output.summary` is raw JSON, not Markdown, with exactly these fields:

```json
{
  "verdict": "APPROVE",
  "artifacts_reviewed": true,
  "scope_attested": true,
  "repository_id": 10,
  "pr_number": 11,
  "base_sha": "<full 64-character lowercase SHA-256 OID>",
  "head_sha": "<full 64-character lowercase SHA-256 OID>",
  "grant": "trial-2026-12",
  "frozen_at": "2026-12-15T12:00:00Z",
  "milestone_id": 123,
  "issue_id": 789,
  "issue_digest": "<the frozen digest>",
  "tier": 1,
  "run_id": 16,
  "run_attempt": 1,
  "artifact_ids": [20, 21]
}
```

Use the complete sorted numeric list of artifact IDs from that attempt: the
F-001/002/003/005/010/012/013/014/029 Playwright bundles, browser harness, and TLC
bundle. The evaluator checks the unique GitHub Actions PR Verification run, all
four jobs in the current attempt, and that artifact metadata is present, unexpired,
and associated with that attempt. Artifact contents are assessed by the reviewer,
not executed or downloaded by the evaluator. Do not provision multiple review
checks from this app for the same head; update the existing check when needed.
After a new verification attempt, review must attest that attempt and its artifacts.
If the existing Verification workflow cannot republish the artifacts on rerun,
use a fresh PR head and obtain new verification and review.

## Run and enforce

- Apply the `milestone-eligibility` PR label to request evaluation. Adding that
  label triggers a run; subsequent supported PR events evaluate only while the
  label is present in the event. The label is routing only: applying it does not
  grant eligibility and removing it does not revoke a grant or invalidate an old
  result. Without the label, the evaluator job is skipped.
- The first run may fail because verification, proof or review is pending. Re-run
  **the latest eligibility run for this PR** from Actions or with
  `gh run rerun <eligibility-run-id>` after the evidence and any cooldown are ready.
  The run remains bound to its original PR head and trusted base. Neither a rerun
  of a stale event nor a green check for a different PR/head counts. Update the PR
  branch to current `main` first when it is behind.
- Locally run `python3 -B -m unittest discover -s .github/milestone_gate -v` to
  exercise the deterministic fixtures. The eligibility workflow runs this exact
  suite using trusted sources. On PRs changing the gate or its workflows, the
  separate `Milestone gate tests` workflow tests proposed code with an isolated
  `pull_request` job, read-only contents access and no configured secrets or
  persisted checkout credentials. It does not evaluate eligibility. There is no
  `knowdom` selector for these standalone tests; keep running the applicable
  repository gates through `knowdom`.
- **Do not activate from this workflow's job name or green result alone.**
  GitHub can treat a skipped job as successful for required-check purposes. Do
  not require the skipped evaluator or the proposed-code test job as proof of
  eligibility. `pull_request_target` uses the base SHA. This workflow does not
  attach a required check to the PR head or handle `merge_group`. A read-only
  evaluation is also point-in-time: GitHub need not invalidate a result on an issue edit, closure,
  milestone change, revoked review, or expiry while the PR head stays the same.
- Activation requires a separate, maintainer-approved protected enforcement
  mechanism that binds eligibility to the current PR head **and** base and
  revalidates the live conditions at merge, including revocation and expiry.
  Configure required existing verification/review checks and source pinning,
  protected `main`, and no implementation or merge-automation bypass. Prove
  strict up-to-date protection; if using a merge queue, prove enforcement also
  covers the queue's merge candidate. Do not assume GitHub's required-check
  selector, required-workflow rules or queue provide these semantics. If the
  available settings or integration cannot guarantee them, keep automatic merge
  off and use the normal human-governed path and its existing mandatory gates.
- Before activation, demonstrate in the protected GitHub environment both an
  eligible merge and rejected merges with no/failed verification, stale head/base,
  absent/spoofed/revoked review, wrong/edited/closed/reopened issue, reverted
  criteria or milestone changes, governance changes, and expired/revoked grant,
  including revocations **after** a successful evaluation. Record the results.
  This repository change does not perform that activation or live test.
- To revoke a grant, remove or narrow it on the protected base. If enforcement is
  ever active, first stop the autonomous merge identity/path and invalidate any
  queued or previously admitted candidates; editing this manifest alone cannot
  retract old green results. A human must approve changes to the grant, policy,
  protected enforcement, or reserved scope. Ineligible PRs may proceed only
  through the existing human process, not through an automation bypass.
