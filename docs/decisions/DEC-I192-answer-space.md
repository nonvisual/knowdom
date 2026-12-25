# DEC-I192-answer-space — Read the pupil's final writing in the answer space

2026-12-25 · Vladimir (maintainer) · [#192](https://github.com/nonvisual/knowdom/issues/192)

Parents need the pupil's final answer, even when wrong, rather than a crossed-out
attempt or a teacher's correction. The maintainer chose the measured `answer-space`
instructions (`bfa14f1b856d`) over retaining the existing prompt or adding a
column-order rule. On 18 synthetic worksheets, the first two GPT-4.1 mini runs
matched 231 and 248 of 271 uniquely identifiable answers ignoring order, versus
227 for the original prompt and 221 for the combined ordering variant.

Use the same instructions on both reads. Results varied, some previously correct
answers regressed and unresolved pairings prevent a definitive ranking. This is
synthetic evidence for one model; parent confirmation remains necessary.
Experiments inheriting production need fresh baselines. Provider selection and
the permitted scope of hosted processing are unchanged.
