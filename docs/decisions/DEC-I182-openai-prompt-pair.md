# DEC-I182-openai-prompt-pair — Two additional synthetic prompt trials

2026-12-23 · Vladimir Fux · [#182](https://github.com/nonvisual/knowdom/issues/182) · [PR #185](https://github.com/nonvisual/knowdom/pull/185)

The maintainer requested two further prompt comparisons against the saved
OpenAI baseline. This extends DEC-I182-synthetic-global-endpoint only to
the existing literal-final and adjacent-marks presets. Reuse the same images,
model, independent reads and scoring rather than changing preprocessing.

The original 40 reservation markers are consumed. The first 37 calls used
the same fixed image sizes, shorter schema and completion ceiling (under
3 cents each); the remaining three blocks reserved $1.50. Even accounting
for $2.61 prior exposure instead of the reported $0.14, three 50-cent blocks
per new preset keep cumulative exposure below the original $20 limit.
Keep old markers intact. No production prompt change follows automatically.
