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
That is a reading-order diagnostic; it does not establish that the answers
match. Unresolved rows receive no mistake points, so the reported severity is
a lower bound. Eight of the 17 trustworthy pages had a coverage mismatch.
Local inference took 56 minutes 57 seconds, including the failed page.

This evidence does not rank prompt variants, measure a quality gain, or satisfy
the official 20-page baseline. Candidate comparisons must disclose the failed
page and unresolved pairing. Authentic labels still need human verification.

## Saved evidence and reproduction

- [Production run and native Pydantic Evals report](production.json), SHA-256
  `bb593b0113cb73fbd2f4a79d55ce60f7518d67084faf641fd4574da2b4f170a3`.
- [Fixed run provenance](fixed-provenance.json): Ollama `0.40.23`,
  `qwen3-vl:8b-instruct` and exact model digest, input fingerprints, scoring
  settings, source fingerprint, and package versions. The run started from
  the working-tree implementation on Git base `62b5b4e`; the source
  fingerprint identifies those changes, not the base commit alone.
- [Synthetic-only experiment driver](synthetic-experiment.py), preserved
  byte-for-byte. To reproduce it with the pinned local model, set
  `KNOWDOM_SYNTHETIC_EXPERIMENT_DIR` to a new owner-only directory outside the
  checkout and `KNOWDOM_OLLAMA_PORT` to the direct loopback listener's port.
  Run `uv run --locked python docs/evidence/worksheet-review-v2/synthetic-experiment.py`.
  It saves and reopens the production run before starting the three candidates.
  Identical settings do not guarantee identical responses.

For the official run, see [Worksheet parser evaluation](../../worksheet-parser-evaluation.md).
