# DEC-I155-worksheet-prompt — Use the anchored local worksheet prompt

2026-12-18 · Vladimir Fux · [#155](https://github.com/nonvisual/knowdom/issues/155) · [PR #172](https://github.com/nonvisual/knowdom/pull/172)

Use the anchored prompt for both local Ollama worksheet reads. Keep the existing
two-read agreement, coverage warnings, and parent review with per-row exclusion.
The maintainer chose the anchored prompt over retaining the baseline or waiting
for another vision model. On the private five-photo corpus it recovered 70/84
readable answers on the tuning set and 30/33 on the holdout, versus 16/84 and
0/33 for the baseline. Accept the measured tradeoff: on holdout the prompt also
produced three wrongly transcribed usable answers and two falsely supported
rows on an unsupported page, versus one falsely supported row for the baseline.
Parents still need to check the review before confirmation. This choice does
not approve a hosted model, publish the corpus, or change which exercises qualify.
