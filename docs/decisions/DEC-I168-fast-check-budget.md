# DEC-I168-fast-check-budget — Require knowdom check to finish under 40 seconds

2026-12-18 · Vladimir Fux · [#168](https://github.com/nonvisual/knowdom/issues/168)

The 30-second cutoff rejected successful suites on
[main (35.08s)](https://github.com/nonvisual/knowdom/actions/runs/50286040021)
and [#165 (37.56s)](https://github.com/nonvisual/knowdom/actions/runs/50295915544/job/155137492960).
Rather than retain that cutoff or introduce a CI-only exception, the
[maintainer chose](https://github.com/nonvisual/knowdom/issues/168#issuecomment-7840923193)
one 40-second limit locally and in CI. This allows ten more seconds for
runner variation. All suites must still pass, elapsed time remains visible,
and a run taking 40 seconds or more fails.
