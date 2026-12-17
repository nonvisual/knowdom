# DEC-I149-exercise-contract — Separate exercise contracts from grade profiles

2026-12-17 · Vladimir Fux · [#149](https://github.com/nonvisual/knowdom/issues/149)

Worksheet parsing, practice generation and grading currently assume the
arithmetic family. Adding new kinds or grades through shared switches would
duplicate rules; a dynamic plugin system would also make the published
contracts and deterministic checks harder to audit.

Use explicit typed, versioned exercise-family contracts. Keep curriculum
targets and age-appropriate resources in separately versioned grade profiles,
so different grades can reuse the same verified exercise and interaction.
The first slice adapts existing arithmetic in place, preserving stored and API
formats, exact grading, and replay. Later slices must show that another family
and another grade can be added without editing shared mission orchestration.
See the [exercise architecture](../20-exercise-types.md).
