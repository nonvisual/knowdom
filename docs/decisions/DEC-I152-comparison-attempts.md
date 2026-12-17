# DEC-I152-comparison-attempts — Give two tries per comparison

2026-12-17 · Vladimir Fux · [#152](https://github.com/nonvisual/knowdom/issues/152)

The runner offers only `<`, `=`, and `>`. Count every submitted answer on
the current exercise, including an unrecognized answer value such as `?`,
as one of two tries. An unrecognized value can never be correct. This keeps
the same two-try rule for every answer instead of giving unknown values a
free retry. Reject requests that cannot be decoded into an answer submission.
Reuse the existing retry and reveal sequence with a place-value hint and
show the correct sign only at reveal. Frozen submissions retain their verdict.
