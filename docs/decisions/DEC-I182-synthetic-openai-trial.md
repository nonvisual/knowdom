# DEC-I182-synthetic-openai-trial — Bound the OpenAI worksheet comparison

2026-12-23 · Vladimir Fux · [#182](https://github.com/nonvisual/knowdom/issues/182) · [PR #185](https://github.com/nonvisual/knowdom/pull/185)

The maintainer wants to measure OpenAI against the local model on the same
18 generated worksheets. Instead of changing the upload worker or using real
photos, use an explicit benchmark command, the production prompt pair, the
existing scoring and parent-review projection, and a cumulative USD 20 ceiling
including retries. Keep the original local-only command as the default.

The maintainer requested a beta exception to DEC-009 for standard OpenAI
processing of these synthetic inputs only. This request is pending policy
review: it is not proof of EU processing or an approved route. The runner
must honor the active inference policy. The upload worker and family photos
are outside the trial.
