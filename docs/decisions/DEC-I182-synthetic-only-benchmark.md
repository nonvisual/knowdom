# DEC-I182-synthetic-only-benchmark — Use only synthetic worksheets for the parser benchmark

2026-12-20 · Vladimir Fux · [#182](https://github.com/nonvisual/knowdom/issues/182) · [PR #183](https://github.com/nonvisual/knowdom/pull/183)

Supersedes the initial corpus mix and authentic-label requirement in
DEC-I182-parser-evaluation. Rather than gate the benchmark on two private,
human-attested photos, use the 18 checked-in synthetic recipes as the whole
benchmark. Any maintainer can generate the inputs and references from the
checkout and rerun the same cases without private data or hosted inference.
Private photos and their draft labels stay out of the benchmark and repository.

Keep the current-production-prompt baseline, local model, Pydantic Evals,
independent scoring methods, and like-for-like comparison requirements. Record
the exact input and software identities; reproducible inputs and settings do
not imply deterministic model responses. Treat missing responses and unresolved
row pairing as limits on the evidence. This benchmark does not measure
performance on authentic handwriting or authorize changing the production prompt.
