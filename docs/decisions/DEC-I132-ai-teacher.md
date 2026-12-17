# DEC-I132-ai-teacher — Design adaptive practice with separate model instances

2026-12-16 · Vladimir Fux · [#132](https://github.com/nonvisual/knowdom/issues/132) · [#144](https://github.com/nonvisual/knowdom/issues/144)

Template variants and LLM drafting into fixed slots both limit how practice
responds to a child's history. For local synthetic M1, design an AI teacher
that proposes evidence-backed hypotheses, topics, prerequisites, allocation
and progression, then drafts fresh numeric exercises. Use different LLM
instances for parsing, creation and independent exercise review. Evaluate
each role and observe the workflow end to end. Reserve word questions for
M2 and deployment rehearsal for M3.

For this scope, supersede DEC-030's fixed allocation for accepted adaptive
plans only. Keep 6/4/2 and verified templates as baseline and recovery.
Preserve DEC-031, deterministic publication, exact keys, grading, FSRS and
rewards. The [design proposal](../19-ai-teacher.md) identifies remaining
policy choices. This direction does not authorize activation, new processors,
retention of child data or a change to the pilot release gates.

2026-12-17 · Vladimir Fux · [#132](https://github.com/nonvisual/knowdom/issues/132)

Implement an opt-in, local-only trial first. Keep evaluation and operational
reports small and inexpensive; do not require a large benchmark for this
local trial. Preserve role-specific provider interfaces so approved API
providers can be added later. Hosted calls and release activation remain
separate decisions.

2026-12-17 · Vladimir Fux · [#132](https://github.com/nonvisual/knowdom/issues/132) · [PR #148](https://github.com/nonvisual/knowdom/pull/148)

The Fresh and Reinforcement recipes from [PR #147](https://github.com/nonvisual/knowdom/pull/147)
supersede the 6/4/2 baseline for this trial. Adaptive planning preserves the
selected recipe's eligibility and quotas, and fallback uses its verified
templates. Keep foreground teaching, optional preparation, and the local
synthetic Langfuse bridge in the trial while addressing the independent review.
