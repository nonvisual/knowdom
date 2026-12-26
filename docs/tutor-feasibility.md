# Can we prepare useful practice without waiting for AI?

Exploratory local trials, 2026-12-26, `516d867`. Synthetic data only.
Apple M5, 24 GB, Ollama 0.40.23, `qwen3-vl:8b-instruct` for vision,
`qwen3:4b-instruct-2507-q4_K_M` for separate teacher, generator and reviewer
processes. Shared weights mean correlated errors are possible. No paid calls.
These are individual observations, not production benchmarks or release gates.

## Can a child start and continue without an upload?

The current planner seeds from `pages[0]`; no zero-page path exists. To test
content supply independently of this restriction, a scratch SymPy simulation
used only multiplication facts. Four examples per form per day for 14 days
gave 168 distinct displayed structures with one positive integer solution
each. All 168 deliberately off-by-one keys disagreed with the solver.
There were only **35 unordered factor pairs** and 10–12 per day. Exact
solvability does not establish a good lesson, retention or curriculum coverage.

Replay: for zero-based day `d`, slot `j = 0..3`, use offsets `s = 0,5,10`
respectively for `c ÷ a = □`, `a × □ = c`, `□ ÷ b = a`. Set
`n = 4*((d+s) mod 14)+j`, `a = 2+floor(n/8)`, `b = 2+(n mod 8)`, `c = ab`.
Substitute a positive integer symbol for the blank before calling `solve`.
Keep visible terms separate: simplifying `c ÷ a` before identifying the
question collapsed 168 structures to 120 in a first, unshifted pass.

For comparison, run `practice_plan.plan_block` on each of `teacher_benchmark`'s
`SMOKE_SOURCE` and `SOURCE` separately with its `KID` and `DAY+d`, sequence
`d+1`, fresh on day zero, then mark the page used and request reinforcement.
Pass all previous drafts newest mission first, no performance history.
Both produced 84 distinct task identities by day seven, 168 by day fourteen.
Each stayed in one format: column addition or inline division. **Enough
numbers, no evidence of useful variety.** Track method and fact family too.

## Can models choose and compose the right work?

Use the [local role setup](../README.md) and `uv run --locked knowdom
test-ai-teacher --suite` with `roles`, `division`, `word-draft` and `smoke`.
Inspect role results even on exit zero. The teacher matched 3/3 fixture
choices; only 3/5 generator rows passed first-pass runtime checks.

A separate scratch probe used `LocalTeacher.open().ask` with a Pydantic
record `op: mul|div`, `a,b,c: integers 1..100`, `blank: a|b|c`. Prompt:
“Generate one equation a op b = c from the given fact family in the specified
form. Include the hidden value.” Send `6 times 9; div blank c`, then
`mul blank b` and `div blank a` with the same prefix; repeat for 7 and 8.
Stop each family at transport failure. An earlier three-record batch had
returned no usable output for any of three divisors.

Of seven single requests, three were unavailable. Four returned in 18.84–25.51 s.
All four hidden values matched independent SymPy solutions. **Only one met
the requested form**: `6 × □ = 54`. The others returned `54 ÷ □ = 6`,
`72 ÷ □ = 9` and `8 × 9 = □` with the wrong blank position. Prefer
selecting a relation and constructing the requested form deterministically.

## Can independent checks catch mistakes?

The reviewer recognized four valid operations, abstained on both malformed
expressions, flagged a commuted duplicate and classified 4/4 division modes.
Both word workflows matched the expected semantics. Across the German and
English reviewer sets (five valid, two invalid), two abstentions and zero
reported false accepts or rejects. These probes do not test arbitrary
explanations, every valid solution path or the rendered tablet view. Check
method, displayed meaning and steps separately from the answer.

## Can vision preserve school evidence?

The `roles` parser first reported provider unavailability during startup.
On retry its arithmetic-only scorer raised on a different row type. Do not
interpret that as a model score. After startup, inspected typed results
directly through `ModelProvider.vision_extractor` with the same sanitization,
DE-BB scope, `teacher_role_eval._synthetic_image` and column fixture:

| Synthetic input | Observed extraction | Seconds |
| --- | --- | ---: |
| Marked column addition | Preserved `47 + 28 = 65` and incorrect mark | 22.31 |
| Two divisions | Preserved `68 : 8 = 8 R 4` and `54 : 9 = 6 R 0` | 35.54 |
| Comparison and neighbours | Correct sign for 8764/8647 and both bounds for 3752 and 5291 | 33.22 |
| `47 + 28 = 65`, `36 : 6 = 6`, `Zeichne ein Quadrat.` | Both answers preserved, drawing excluded, page labelled complete | 30.28 |
| Blank | Abstained | 5.55 |

These are successful retries or direct observations, not a random sample.
Show exclusions even for complete pages. Reliability on unfamiliar layouts,
ambiguous handwriting and crossed-out corrections remains unknown.

## What should happen before a child presses Start?

| Local CLI run | Wall time | Input / output tokens from traces | Result |
| --- | ---: | ---: | --- |
| Addition smoke | 6.95 s | 1,807 / 216 | 12/12 model items passed independent arithmetic |
| Division | 9.66 s | 2,449 / 294 | Objective mismatch after retry; 12 templates, zero model items served |

Prepare asynchronously and maintain a verified reserve. Count failed attempts
in cost: sum input and output tokens at the selected route's respective
rates, plus image processing, divided by usable sessions. No hosted rate,
energy cost, sustained throughput or tail latency was measured.

**Next evidence needed:** replay unseen synthetic mixed pages with a scorer
covering all supported types; challenge wrong methods, units, hints and
ambiguous wording; compare proposed lessons with a grade-only baseline on
the same scripted learner histories. Only subsequent authorized family
evaluation can establish independence and transfer to school.
