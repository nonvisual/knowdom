# DEC-I182-pydantic-evals — Use Pydantic Evals for worksheet evaluation

2026-12-20 · Vladimir Fux · [#182](https://github.com/nonvisual/knowdom/issues/182)

Use Pydantic Evals to run the worksheet cases and produce a structured evaluation
report locally. The maintainer chose it after comparing the existing runner,
Inspect AI, Promptfoo and hosted tracking options. A synthetic spike verified
that it can run a typed Python function, apply two independent evaluators and
reopen the report with its case outputs, scores and experiment metadata.

Keep the dependency in development tooling. Reuse the production parser and
keep Knowdom’s row matching, scoring methods and saved-baseline compatibility
rules explicit. Keep authentic data and detailed reports local without hosted
tracing or evaluation. The corpus, scoring defaults and baseline-first sequence
in DEC-I182-parser-evaluation still apply.
