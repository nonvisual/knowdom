# Dense worksheets: two reads can agree on an invented sign

Keep the current reader while [#306](https://github.com/nonvisual/knowdom/issues/306)
remains open. None of the six prompt changes passed the tilted-page test.
This experiment used synthetic pages only. It does not establish accuracy
on a family's worksheet.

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
[catalog](../../benchmarks/worksheet/prompts.toml). The clean run used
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

Next experiment: keep all four edges visible and test straightening and
resizing separately with the production prompt. Check blanks and handwritten
errors on fresh pages before considering a change to photo processing.
