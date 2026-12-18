# Worksheet prompt evaluation for #155

The [maintainer decision](decisions/DEC-I155-worksheet-prompt.md) selects the
anchored prompt for local Ollama. On the five supplied images it recovered
**100/117** exact usable answers, compared with **16/117** for the pre-change
#155 prompt. The selected prompt also let false rows through parent review;
these results do not establish reliability on other worksheets.

## What ran

- Runtime: Ollama `0.40.23`, on the local Mac.
- Model: `qwen3-vl:8b-instruct`, digest
  `70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb`.
- Extraction path: same schema, two model reads, reconciliation and preview
  rules as the worker. Prompts are the only experimental variable. The baseline
  already knows about neighbours; it is the original prompt on the #155 branch,
  not the then-current `main` prompt.
- Corpus v1: five private images, three tuning pages (84 readable answers),
  two holdout pages (33 readable answers, including a page with no eligible
  rows). Labels SHA-256:
  `2daaec380db92d9a82dc1f1b1df5c5251a41a825ff1c6c40575b6667baf37ccd`.
  Labels were visually transcribed; the existing approved 16-row arithmetic
  reference was reused. The new labels were not independently human-audited.
- Prompt versions are hashes of the UTF-8 output of Python
  `json.dumps((first_read_instructions, reread_prefix))`. The version covers
  both texts: the second read prepends the prefix to the first read's instructions.

| Prompt | Version (SHA-256) |
|---|---|
| `baseline` | `0249951a181bb078c6df18640369c1ee764cc8c5c9b496f2acd84ae82057a16a` |
| `sections` | `6dbd481f85f68c5ffe63a6175b818db68bcc115970cada5ab617970789ceee89` |
| `balanced` | `22910ad1fc8987b6ee54ba327327ca08fd9192430d6d94f9d97b0d60228b9034` |
| `literal` | `aacb6839d0d19baa73c9f310fa618fad9e935e1acd78e7e19634d94e5864a7c1` |
| `anchored` | `ef065be552d5ecc43e63993b33e8782da1e8e58610b78699345aad3e1f1744cc` |

## Results after reconciliation

| Split | Prompt | Exact usable / readable | Exact teacher marks / readable | Wrong usable | Blank or unclear scored usable | Extra usable | Total wall time |
|---|---|---:|---:|---:|---:|---:|---:|
| Tune | `baseline` | 16/84 | 13/84 | 0 | 0 | 0 | 294 s |
| Tune | `sections` | 28/84 | 13/84 | 1 | 7 | 0 | 242 s |
| Tune | `balanced` | 71/84 | 57/84 | 2 | 13 | 8 | 299 s |
| Tune | `literal` | 28/84 | 13/84 | 1 | 7 | 8 | 250 s |
| Tune | `anchored` | 70/84 | 56/84 | 2 | 8 | 6 | 297 s |
| Holdout | `baseline` | 0/33 | 0/33 | 0 | 0 | 1 | 179 s |
| Holdout | `anchored` | 30/33 | 33/33 | 3 | 0 | 2 | 254 s |

“Exact usable” means the written answer matched the reference and the row could
be confirmed. “Extra usable” includes unsupported identities and duplicates;
the holdout extras were addition and subtraction on the negative-control page.
The three wrongly transcribed holdout answers were comparison signs. Blank and
unclear labels include overwritten work intentionally left unscored. Teacher
marks are measured separately and are advisory. Timings are a single local run
per measured variant and include both reads and any retries.

The `compact` variant timed out before completing the tuning split and was not
ranked. `anchored` was selected before running the holdout: it reduced extra
rows from eight to six while losing one exact answer versus `balanced`. No
holdout results were used to edit the prompt.

## Synthetic mixed-layout regression

The same model and runtime ran the production anchored prompt on the 12
checked-in synthetic layouts. This is separate from the five-photo evaluation.
It recovered **17/18 usable rows**, with **zero false supports**. Both neighbour
layouts passed, including the addition alongside the thousands row that the
original #155 prompt missed. The exact layout benchmark reported **9/12**
and exited nonzero: the model missed an intact addition on a cropped page,
omitted a blank neighbour row on a side-by-side page, and rejected the
number-word-only page instead of returning an explicit exclusion. The latter
two layouts lost no confirmable work.

The maintainer [accepted the two specified OCR limitations](decisions/DEC-I155-worksheet-coverage-limits.md)
for the current local model. The exact-layout benchmark remains nonzero.

## Reproduce locally

Use the [external corpus evaluator](../README.md#real-local-worksheet-extraction-opt-in)
with `--prompt baseline --prompt anchored`, the matching `--split`, and a fresh
output directory. Image bytes, labels, and per-read reports remain outside Git.
Run `uv run --locked knowdom compare-worksheet --suite comparisons` against
the same offline local model to reproduce the synthetic benchmark.
