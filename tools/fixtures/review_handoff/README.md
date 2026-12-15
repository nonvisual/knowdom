# Review handoff fixture (#123)

`github.json` preserves the relevant public REST evidence from
[Verification run 49624923198, attempt 1](https://github.com/nonvisual/knowdom/actions/runs/49624923198/attempts/1)
for PR #121. Its sources are the attempt, attempt jobs and run artifacts
REST endpoints. It omits actor and runner details, raw content and unrelated
steps. Repeated job fields, artifact name suffixes, and artifact origin/expiry
fields are factored out but replayed in the GitHub response shape. The jobs
preserve the actual parallel layout, including examples of conditionally
skipped steps on otherwise successful shards.

Each `<job-id>.log` replays excerpts of the CLI output from one of the four
parallel test jobs:

```sh
gh run view 49624923198 -R nonvisual/knowdom --attempt 1 --job <job-id> --log
```

| Job ID | Job |
| --- | --- |
| `152829975775` | Non-browser tests |
| `152829975060` | Browser tests (progress and smoke) |
| `152829975660` | Browser tests (review and login) |
| `152829975739` | Browser tests (onboarding and missions) |

The excerpts omit setup, environment dumps, unrelated job steps and blank
messages, and replace the runner checkout path with `/workspace`. They retain
the tab-separated columns, timestamps, group markers, indentation, named
execution rows, real suite totals and diagnostics such as the Playwright
invocation and property replay output. The non-browser totals are 44 unittest,
198 pytest, 30 Vitest and 26 exercise cases. The negative cases remove required
summaries one at a time across all four jobs, or remove the declared unittest
row while leaving the passing totals intact. Neither variant reaches the
simulated reviewer or publishes a success.

The test freezes the clock just after the run. The pinned test source is the
actual `tools/test_backend_boundaries.py` file from the recorded head.
The PR intent and diff are narrow surrogates: the source PR changed frontend
files and would require visual evidence outside the adapter's scope. GitHub
writes and the reviewer response are simulated. No live review, publication,
credentials or network access are needed for replay.
