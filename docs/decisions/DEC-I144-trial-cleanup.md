# DEC-I144-trial-cleanup — Restrict and dispose of synthetic traces

2026-12-17 · Vladimir Fux · [#144](https://github.com/nonvisual/knowdom/issues/144) · [PR #148](https://github.com/nonvisual/knowdom/pull/148)

For DEC-I144-local-langfuse, use an operator-only, loopback-bound disposable
project instead of a shared project or network listener. Export only
allowlisted synthetic metadata, excluding prompts, responses, images and
learner identifiers. Delete the trial project and source logs immediately
after verification; the exporter age filter does not provide deletion.
Preserve unrelated projects and records. This limits exposure while allowing
the operator to verify joins and retries with the real collector.
