# #155 grading coverage

Measured the full `knowdom test --seed 237` driver at base `18364b4` and
implementation `b89b7c0` on Python 3.12.11 using Coverage.py 7.13.4. Both
driver runs passed. The follow-up commit changes only Markdown, so the
measured core source and tests are identical. Coverage.py traced the
Python test subprocesses with branch coverage enabled.

| Core module | Base statements | Head statements | Base branch arcs | Head branch arcs |
|---|---:|---:|---:|---:|
| `numeric_grading.py` | 60/64 (93.75%) | 71/75 (94.67%) | 12/14 (85.71%) | 16/18 (88.89%) |
| `neighbours.py` | Not present | 7/7 (100%) | Not present | No conditional branches |

No changed statements or branch arcs were missed. The four uncovered
statements in `numeric_grading.py` and both missed arcs are unchanged
from the base: `resolved` and `review_rating` (base 95, 99–101; head
114, 118–120; arcs 99→100 and 99→101 shift to 118→119 and 118→120).
This report covers the unit and property-test driver; it does not count
Postgres or browser execution.

## Reproduce

In each checkout, install the locked application and frontend dependencies.
Install `coverage==7.13.4` into the checkout's disposable `.venv` with
`uv pip install --python .venv/bin/python coverage==7.13.4`; it is not a
project dependency. Save the following config outside the repo:

```ini
[run]
branch = True
patch = subprocess
include =
    */app/core/numeric_grading.py
    */app/core/neighbours.py
relative_files = True
```

Set `COVERAGE_RCFILE` to the absolute config path and `COVERAGE_FILE` to a
fresh absolute output path for each checkout, then run:

```sh
.venv/bin/coverage run -m app.cli test --seed 237
.venv/bin/coverage combine
.venv/bin/coverage report -m
.venv/bin/coverage json -o "$COVERAGE_FILE.json"
```
