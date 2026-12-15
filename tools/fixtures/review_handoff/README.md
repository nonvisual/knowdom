# Review handoff fixture (#123)

`github.json` preserves the relevant public REST evidence from
[Verification run 49624923198, attempt 1](https://github.com/nonvisual/knowdom/actions/runs/49624923198/attempts/1)
for PR #121. Its sources are the attempt, attempt jobs and run artifacts
REST endpoints. It omits actor and runner details, raw content and unrelated
steps. Repeated job fields, artifact name suffixes, and artifact origin/expiry
fields are factored out but replayed in the GitHub response shape. The jobs
preserve the actual parallel layout, including examples of conditionally
skipped steps on otherwise successful shards.

The test freezes the clock just after the run. The PR's intent, diff, test
source, textual job log excerpts and reviewer response are simulated.
No live review, publication, credential, or network access is needed to run it.
