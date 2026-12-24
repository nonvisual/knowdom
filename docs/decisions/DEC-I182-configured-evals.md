# DEC-I182-configured-evals — Configure worksheet models and prompts independently

2026-12-23 · Vladimir Fux · [#182](https://github.com/nonvisual/knowdom/issues/182) · [PR #185](https://github.com/nonvisual/knowdom/pull/185)

The maintainer requested a reusable benchmark where adding models or prompts
does not require changing Python. Replace the separate paid trial runner with
one synthetic Pydantic Evals path and a checked-in TOML catalog. Keep wire
protocols in adapters and the production reader as the default. Avoid another
evaluation framework and per-model branches. Preserve the baseline-first
protocol, strict paired comparison, private evidence and explicit paid opt-in.
The earlier trials consumed at most $7.11 in reservations. Further dispatch
requires authorization and shares the remaining $12.89 across configurations.
This refactor authorizes no new paid runs or processing of family photos.
