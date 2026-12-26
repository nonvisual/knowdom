# DEC-I178-immutable-exercises — Save each published exercise under one ID

2026-12-26 · Vladimir Fux · [#178](https://github.com/nonvisual/knowdom/issues/178) · [PR #199](https://github.com/nonvisual/knowdom/pull/199)

To reproduce a grade, Knowdom needs the exact question, help and grading
rule used during the lesson. Instead of storing an exercise instance and
its versions separately, give each published exercise one ID and never
change its contents. Sessions and attempts reference that ID directly.

Changing even a hint requires a newly verified exercise with a new ID.
The library can retire the original from future selection while preserving
it for unfinished lessons and past attempts. This avoids a separate revision
history for generated questions.
