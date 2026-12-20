# Worksheet parser: production-prompt synthetic baseline

This [#182](https://github.com/nonvisual/knowdom/issues/182) run used all 18
generated `worksheet-review/v2` pages, the production prompt, and the normal
local parser and parent-review projection. It did not use authentic photos.

**Result: 42.61% weighted accuracy and 3 confirmed mistake points on 17 of 18
pages.** Page `synthetic-17` did not return a trustworthy result and its 15
reference exercises are excluded from the scores below.

| Accuracy dimension | Matched / reference | Accuracy |
| --- | ---: | ---: |
| Exercise detection | 112 / 262 | 42.75% |
| Exercise type | 112 / 262 | 42.75% |
| Printed values and structure | 112 / 262 | 42.75% |
| Final written answer | 111 / 262 | 42.37% |
| Teacher mark | 112 / 262 | 42.75% |

The scorer found 111 exact rows, 25 definite omissions, and one confident
guess on genuinely ambiguous handwriting (3 points, or 0.0115 per scored
reference). It could not pair 125 reference rows and 124 observed rows.
Ignoring order finds the same printed task in 115 of those unresolved pairs.
For example, `synthetic-01` returned all 14 printed tasks but read across the
first section's columns (`1, 4, 2, 5, 3, 6`) rather than down each column.
That does not establish that the answers match. Unresolved rows receive no
mistake points, so the reported severity is
a lower bound. Eight of the 17 trustworthy pages had a coverage mismatch.
Local inference took 56 minutes 57 seconds, including the failed page.

This diagnostic archive predates the synthetic-only CLI. It neither establishes
a complete benchmark baseline nor ranks prompt variants. The official runner
and comparator reject its format; do not rename, convert or reuse it as their
baseline. The same 18 recipes now make up the official benchmark, but the
unavailable page and unresolved pairing still limit what this run can show.

## Saved evidence and reproduction

- [Production run and native Pydantic Evals report](production.json), SHA-256
  `bb593b0113cb73fbd2f4a79d55ce60f7518d67084faf641fd4574da2b4f170a3`.
- [Fixed run provenance](fixed-provenance.json): Ollama `0.40.23`,
  `qwen3-vl:8b-instruct` and exact model digest, input fingerprints, scoring
  settings, source fingerprint, and package versions. The run started from
  the working-tree implementation on Git base `62b5b4e`. All 184 source files
  in the fingerprint match the initial [PR snapshot `7fe03a3`](https://github.com/nonvisual/knowdom/commit/7fe03a30b2568d2f73e4e24709155023aecb1456c42b1511a08529aff38ff48f).
- [Historical experiment driver](synthetic-experiment.py), preserved
  byte-for-byte to document how this archive was generated. It depends on the
  original working-tree code identified by the saved fingerprint. It is not
  the rerun command for the current checkout.

For the official run, see [Worksheet parser evaluation](../../worksheet-parser-evaluation.md).
