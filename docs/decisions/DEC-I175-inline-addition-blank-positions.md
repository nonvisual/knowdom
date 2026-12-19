# DEC-I175-inline-addition-blank-positions — Support either missing addend

2026-12-19 · Vladimir Fux · [#175](https://github.com/nonvisual/knowdom/issues/175) · [PR #176](https://github.com/nonvisual/knowdom/pull/176)

The initial slice covered the result and second-addend blanks. The maintainer
approved including the first-addend blank now rather than leaving equivalent
inline addition worksheets for a follow-up. Both missing addends are solved the
same way, so all three positions share the arithmetic format, exact verifier,
and numeric input. Worksheet reading, review, practice and history must
preserve the chosen position. Existing records without a position still mean
a result blank. Other operations and layouts remain outside this extension.
