# DEC-I184-fast-check-timing — Separate the feedback target from the failure limit

2026-12-23 · Vladimir Fux · [#184](https://github.com/nonvisual/knowdom/issues/184)

Supersedes [DEC-I168](DEC-I168-fast-check-budget.md) and the issue's original
unchanged-threshold constraint. Passing suites exceeded 40 seconds on
[#183](https://github.com/nonvisual/knowdom/actions/runs/50671200803/job/156355413409),
[#185](https://github.com/nonvisual/knowdom/actions/runs/51297091068/job/158462458109)
and [#187](https://github.com/nonvisual/knowdom/actions/runs/51304488108/job/158490496944).
On #187 the same seed took 20.79 seconds locally and 49.19 then 46.94 in CI.

Rather than retain a noisy cutoff or simply raise the target, the maintainer
approved a warning at 40 seconds and a hard failure at 90 seconds locally and
in CI. This leaves room for observed runner variation while blocking severe
slowdowns. Any failed check still blocks regardless of elapsed time. Retain
per-run stage timings for investigating regressions separately. The policy
changes the disposition of slow results, not the work performed.
