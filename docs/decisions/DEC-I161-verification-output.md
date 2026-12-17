# DEC-I161-verification-output — Summarize verification output for agents

2026-12-17 · Vladimir Fux · [#161](https://github.com/nonvisual/knowdom/issues/161)

Verbose verification transcripts crowd out issue context. Instead of asking
each agent to filter raw output, default to bounded summaries for fast checks,
browser flows and CI review-package inspection. Provide explicit summary and
full modes and point omissions back to the complete evidence.

This changes presentation only. Preserve gate requirements, exit codes, CI
consumers, redaction and evidence retention. Missing or skipped evidence must
remain distinguishable from a pass.
