# Tools for development sessions

Run these commands from a trusted Knowdom checkout at the repository root.
The first two use authenticated, read-only GitHub requests. Keep the output
local: issue descriptions and review findings may contain private information.

## Brief a worker

```sh
uv run --locked knowdom context --issue 152 --role planner
```

Choose `planner`, `implementer`, `reviewer` or `product-tester`. Each handoff
points to that role's instructions and describes the expected result. The
compact version gives repository paths relative to the printed commit.
Use `git show <sha>:<path>` for a different checkout. Omit `--role` for
full links. Both forms retain the issue, discussion, decisions, gaps and
snapshot fingerprint. Missing comments still cause a nonzero exit.

Share one briefing across planning and implementation. Refresh at the reviewed
head for manual review and after changes to the issue or comments. Confirm
approval separately using the [handoff rules](11-autonomous-development.md#issue-handoff).

## Prepare a manual review

After CI succeeds, set `PR` and `HEAD` to the PR number and full reviewed SHA.

```sh
packet=$(mktemp)
uv run --locked knowdom evidence collect --pr "$PR" --head "$HEAD" > "$packet"
uv run --locked knowdom evidence validate --pr "$PR" --head "$HEAD" --package "$packet"
```

`collect` writes the existing [review package](18-review-controller.md) as
JSON. It requires an open, ready, same-repository PR against `main` with a
linked issue. For a recheck, supply the same `--previous-comment ID` to both
commands. Draft stack layers remain outside this exporter's scope.

`validate` reads live evidence even without `--package`. With it, any
change to the package requires recollection. It checks the CI run, attempt,
jobs, artifact manifest and any `Review-Test:` declarations in the PR body.
The manual package includes the optional fast-check timing report only when
its name matches the PR's current test merge commit and run attempt. The
unattended controller keeps its separate artifact requirements.
Add repeatable requirements for specific cases and exact archive paths:

```sh
uv run --locked knowdom evidence validate --pr "$PR" --head "$HEAD" \
  --test unittest:tools.test_agent_usage.UsageTests.test_scoped_totals_and_linked_workers \
  --screen F-013:phone.png:390x844
```

Replace the example file and dimensions with the required PNG pixel size.
The check verifies the downloaded archive digest, filename, PNG chunks and
dimensions. It reads only the requested entries in memory (128 MiB archive,
16 MiB per PNG). A pixel size alone cannot prove the viewport, content or
interaction. Watch the recording and inspect the actual screenshots.

Test runners are `unittest`, `pytest` and `exercise`. The command uses the
reviewer's strict log and pinned source checks. Missing, truncated or
unsupported evidence exits nonzero. Unrequested proof is marked unchecked.
Review the remaining artifacts, decisions and criteria independently.
These commands cannot approve, post, dispatch or merge.

## Measure a run

```sh
uv run --locked knowdom usage --last 7d --by-role --duplicates
uv run --locked knowdom usage --session "$SESSION" --json
uv run --locked knowdom usage --pr 17 --labels "$LABELS" --by-role
```

This reads the local OpenCode v2 SQLite database in read-only mode. Use
`--db PATH` for a compatible snapshot. Sessions belong to the Git project's
main worktree. `--last` selects by creation time and reports lifetime totals.
Repeat `--session` to combine roots and their recorded descendants. Each
session counts once. Omit `--by-role` to list IDs.

T3 can create workers without a recorded parent or role. To account for these,
use a private JSON file with verified session IDs. PR filtering needs this
file. A child inherits the nearest labeled PR unless it has its own.

```json
{
  "ses_root": {"pr": 17, "role": "coordinator"},
  "ses_child": {"parent": "ses_root", "role": "reviewer"}
}
```

The report separates fresh input, cache reads and writes, output and reasoning.
`tool_chars` counts text characters, including repeated text. `--duplicates`
hashes individual tool text blocks longer than 500 characters locally and
counts characters after the first identical copy across selected sessions.
It prints neither content nor hashes. Independent checks can legitimately
repeat reads, so this number alone cannot establish waste. `tool_errors`
counts recorded tool errors. Summed session spans include idle and concurrent
time. Compare similar work and check quality alongside usage. The report
doesn't infer price, PR ownership or findings from conversation text.

## Keep tool responses short

Start with `knowdom check --output summary` and `knowdom e2e --flow smoke
--output summary`. Retain the full logs. For source changes start with
`git diff --stat`, then inspect the affected files. In OpenCode's Code Mode,
select the needed fields from T3 responses before returning them. For example,
return the head SHA, failing job names and links, then inspect the relevant
job. Use a PR watch while waiting for changes. Preserve missing or truncated
results as gaps.

RTK can shorten shell output; Serena can locate definitions and references.
Neither is required. Before enabling either, compare the same tasks with and
without it, including fresh tokens, elapsed time and missed evidence. Keep
verification commands and original logs intact.
