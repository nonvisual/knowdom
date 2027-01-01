# DEC-I306-dense-reader — Repair the production reader for dense worksheets

2026-12-31 · Vladimir Fux · [#306](https://github.com/nonvisual/knowdom/issues/306) · [#320](https://github.com/nonvisual/knowdom/pull/320)

The maintainer requested a production repair with a representative synthetic
regression in Evals. Prompt experiments alone either lost whole sections or
invented a sign in a blank space. Continue from those results and test the
reader used for real uploads. Preserve the full worksheet, independent reads,
uncertainty and parent confirmation. Use local inference and synthetic
fixtures. This does not authorize extra fallback calls or weaker agreement.
