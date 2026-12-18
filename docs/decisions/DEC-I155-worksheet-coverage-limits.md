# DEC-I155-worksheet-coverage-limits — Accept two observed local OCR misses

2026-12-18 · Vladimir Fux · [#155](https://github.com/nonvisual/knowdom/issues/155) · [PR #172](https://github.com/nonvisual/knowdom/pull/172)

The maintainer chose to keep the anchored prompt rather than block this
exercise release on two misses from the synthetic live benchmark. An intact
addition beside a clipped task may be lost when neither read produces an
agreed usable row; the baseline also missed that benchmark row. A blank
neighbour row can be omitted from a mixed page while the agreed comparisons
remain confirmable with a coverage warning.

Accept those specific limits for the current local model. The acceptance
criterion to preserve supported sibling work still applies to rows the two
reads corroborate; it does not require the model to recover either missed
row in these cases. Keep the existing warning, no-usable-row rejection and
parent exclusion rules. Do not infer missing rows or relax the benchmark
scorer. Its nonzero result remains visible in the evaluation report.
