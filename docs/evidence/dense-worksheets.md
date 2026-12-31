# Dense worksheets: local production reader results

The local reader now straightens tilted full pages and compensates for
uneven light on dim paper. It asks both reads to inspect the ink inside
comparison boxes. For dim photos the first read also checks each printed
centre before counting another neighbour task. The original sanitized
upload, ordered agreement rules and confirmation process stay unchanged.

## What survived parent review?

On four synthetic mixed photos, every one of the 120 written answers was
available for review with the correct printed task, answer and mark.
No proposed answer filled a blank. A fresh dim page produced an invented
equals sign on the second read. The first read omitted it, so reconciliation
removed it and flagged incomplete coverage.

| Production run | First / second usable | Matching proposals | Weighted accuracy | Mistake points per reference | Seconds |
|---|---:|---:|---:|---:|---:|
| Tilted | 30 / 30 | 30/30 | 28.57% | 0 | 185.0 |
| Second tilt and three controls | 30 / 30 on mixed page | 30/30 plus one linked split | 25.58% | 0 | 257.9 |
| Uneven light | 30 / 30 | 30/30 | 62.86% | 0 | 223.3 |
| Fresh dim page | 30 / 31 | 30/30 | 28.57% | 0 | 212.6 |

These are separate measures. The ordered scorer could only align 10/35,
11/43, 22/35 and 10/35 rows respectively on all five dimensions. It left
50, 49, 26 and 49 entries unresolved because the reader traversed columns
in a different order. Both scores are provisional. The additional check
matches each complete proposal at most once against unique synthetic tasks,
independently of their order. It does not change scoring or production matching.
The original two tilted runs had 0% and 2.33% weighted accuracy with no
confirmed mistake points and 99 unresolved entries each. The pipeline
changed, so these runs cannot establish a prompt-only ranking.

The grid produced no proposals. The linked division survived. On three
separate divisions the reread proposed a false split and the matcher
rejected it. All three are still omitted, as in the original run.
This is a remaining limitation. The original 18 clean recipe images pass
through unchanged. These results cover synthetic photos and cannot
establish accuracy on family handwriting.

The local F-027-release browser test confirmed the original 16 additions
and then 30 answers on the tilted page, including three incorrect answers.
It used the real local worker and an isolated PostgreSQL database.

## Earlier prompt-only investigation

None of the six initial prompt changes passed the tilted-page test.

## What did the reader see?

The clean page contains four unsupported tables, 15 comparisons (one blank)
and eight pairs each of neighbouring hundreds and thousands. Three written
answers are deliberately wrong. Production copied all 30 written answers
and left the blank empty in both reads (214.1 seconds). Scaling the sheet to
70% and rotating it five degrees inside a full frame gave 64 exclusions on
each read. All four edges remained visible. This varies two factors together.

## Which instructions helped?

Pydantic Evals used local Qwen3-VL 8B Instruct (`70e58e37beb1`) on Ollama
0.40.23. Each experiment ran once. Each cell below counts **matching written
answers / other usable proposals**. We matched each task, answer and mark
once, regardless of order. This supplements the ordered scorer: reordered
rows left unresolved alignments, so its aggregate scores cannot rank prompts.
“Agreed” is what a parent could confirm.

| Tilted page, prompt version | First | Second | Agreed | Seconds |
|---|---:|---:|---:|---:|
| production@44c5a78dd288 | 0/0 | 0/0 | 0/0 | 134.3 |
| section-scan@b6af09d222a4 | 0/0 | 30/3 | 0/0 | 184.6 |
| compact-sections@469b44269ad1 | 30/1 | 30/1 | 30/1 | 195.5 |
| inspect-boxes@a042fd88f3ef | 30/1 | 30/1 | 30/1 | 215.1 |
| independent-ink@9e099dbf1218 | 30/1 | 30/1 | 30/1 | 213.1 |
| blank-example@4efa74017056 | 0/0 | 30/3 | 0/0 | 187.8 |
| split-rule-only@56b422632775 | 0/0 | 30/3 | 0/0 | 179.7 |

The last diagnostic used an in-memory catalog entry removing just the
worked example from the production split instructions, from ` For a displayed task`
up to but excluding ` Copy each actual answer`. Other variants live in the
[experiment catalog](https://github.com/nonvisual/knowdom/blob/e78b95e/benchmarks/worksheet/prompts.toml). The clean run used
`3dd2782`; the tilted comparisons shared a baseline from `f0aa5ad`.
The reports record the resolved text for each run, including catalog edits.

## Did the result transfer?

On the held-out mixed page (`d371111`), production again returned 64 exclusions
twice (144.8 s). `inspect-boxes` copied all 30 written answers in both reads
but inserted `=` in the blank twice (247.7 s). It had inserted `<` on the
tuning page. Both drafts reported complete coverage.

Neither prompt proposed an answer on the grid alone. Both retained the
linked split and all three written values. Both lost all three separate
divisions: the first read copied them and the second grouped them into a
split. Production even copied the operands and answers from its own prompt
example. Reconciliation prevented either false split reaching a parent.

## Could a parent confirm the invented answer?

Yes. A supplemental replay reconstructed both normalized tuning reads,
checked the reconciled rows against the saved results and used the parent
API with isolated PostgreSQL. Production had no usable answers and returned
409 on confirmation. `inspect-boxes` offered 31. Explicitly excluding the
invented sign left 30 matching answers in the saved receipt after reload.
The benchmark saved no private photo. There was no live model call in this
replay and no child participated.

This earlier replay explains why the prompt alone was rejected. The later
production browser test required no manual exclusion.
