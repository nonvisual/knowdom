# DEC-I132-bounded-division — Bound division proposals

2026-12-17 · Vladimir Fux · [#132](https://github.com/nonvisual/knowdom/issues/132) · [PR #148](https://github.com/nonvisual/knowdom/pull/148)

For the local arithmetic trial, retain the quotient seed, divisor and
remainder selector instead of asking the generator for direct operands.
This reduces invalid proposals while keeping the choice of exercise with
the generator. Knowdom constructs the operands, independently verifies
the result and owns the key. A seed is never accepted as a grading key.
