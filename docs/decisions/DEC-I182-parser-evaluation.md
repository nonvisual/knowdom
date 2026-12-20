# DEC-I182-parser-evaluation — Baseline worksheet review before tuning prompts

2026-12-20 · Vladimir Fux · [#182](https://github.com/nonvisual/knowdom/issues/182)

Use the current local model, prompt and parent-review extraction pipeline to
save a baseline before comparing prompt variants on identical inputs. Start
with 20 worksheets: 18 synthetic and the two supplied photos with
human-verified labels. Add more authentic examples in a later dataset version.
Keep the supplied originals local and apply existing privacy rules. DEC-038
continues to govern which example may be published. Defer model and provider
comparisons; the first experiment uses no hosted inference.

Use two independently replaceable scoring methods rather than a single rank.
The starting accuracy weights are 15% detection, 15% exercise type, 25%
printed values and structure, 35% final written answer and 10% teacher mark.
The starting mistake penalties are 5 for an invented exercise and 3 for a
usable row with a silent task or answer error, including a confident guess on
ambiguous handwriting. Count the worst penalty once per row. Omissions and
teacher-mark errors affect accuracy only. Appropriate abstention has no
penalty. Keep methods and settings configurable and identify both in reports.

Keep prior baselines and compare only like-for-like runs. Prefer improvements
on one score without a loss on the other; the maintainer decides trade-offs.
Use generated reports with case-level evidence so developers and agents can
iterate without paid CI inference or automatic adoption.
