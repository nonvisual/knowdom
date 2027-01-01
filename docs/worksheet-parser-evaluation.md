# Worksheet parser evaluation (F-002/F-027)

Use [#182](https://github.com/nonvisual/knowdom/issues/182) and
[the synthetic-only decision](decisions/DEC-I182-synthetic-only-benchmark.md)
to decide what to test.
[Pydantic Evals](decisions/DEC-I182-pydantic-evals.md) runs the cases locally
and scores them one at a time. It receives only opaque page IDs, not image
bytes, file paths or row transcriptions. Tracing is suppressed.
Keep live inference out of CI. The previous corpus runner and its JSON
comparator still work as before; their historical `baseline` preset is
**not** the production prompt.

The [archived production-prompt run](evidence/worksheet-review-v2/README.md) is
diagnostic only: one page was unavailable and row pairing was unresolved. It
uses a historical format and cannot serve as a baseline for these commands.

## Quick start: try a model or prompt

Add a profile for an existing provider in
[benchmarks/worksheet/models.toml](../benchmarks/worksheet/models.toml):

```toml
[second]
provider = "ollama"
model = "installed-model:tag"
```

Add a candidate independently in
[benchmarks/worksheet/prompts.toml](../benchmarks/worksheet/prompts.toml):

```toml
[columns]
suffix = "Finish each printed column before moving to the next."
```

Run from the checkout. Listing the catalog does not call a model.

```sh
uv run --locked knowdom worksheet-corpus --v2 --list
uv run --locked knowdom worksheet-corpus --v2 \
  --model qwen --prompt literal-final --prompt adjacent-marks \
  --output-dir "$HOME/knowdom-worksheet-runs/first"
```

Repeat `--model` to compare models. Each model runs production once, then
each distinct candidate once. Read `summary.md` for the whole matrix,
`<model>.<prompt>.md` for a paired comparison against that model's baseline,
and the JSON files for exact requests' settings, scores and native reports.
The summary is descriptive across models. Strict paired reports reject model
or pipeline changes. Use `--output` with `--baseline` below to reuse a saved
baseline instead of paying to rerun it.

For authorized synthetic hosted trials only, select `--model mini --allow-hosted`
with `uv run --locked --env-file /path/to/.env.remote knowdom ...`. The
environment supplies `KNOWDOM_SYNTHETIC_OPENAI_ENDPOINT` (standard OpenAI
Chat Completions), `KNOWDOM_OPENAI_VISION_PROJECT`, `KNOWDOM_OPENAI_VISION_SECRET_REF=OPENAI_API_KEY`
and `OPENAI_API_KEY`. The model comes from the catalog. Set a conservative
`request_cents` upper bound for **each** hosted profile, including the full
image, text, schema and max output at that model's prices. Reservations share
one ledger across retries and profiles. There is no live inference on `--list`.

### Dense mixed pages

For [#306](https://github.com/nonvisual/knowdom/issues/306), use `--corpus`
with local Ollama. Omitting it keeps the original 18 pages. The new suites
share the original evaluators and require separate production baselines.

```sh
uv run --locked knowdom worksheet-corpus --v2 --model qwen \
  --corpus dense-tune/v1 --output-dir "$HOME/knowdom-worksheet-runs/clean"
uv run --locked knowdom worksheet-corpus --v2 --model qwen \
  --corpus dense-photo/v1 --check-dense \
  --output "$HOME/knowdom-worksheet-runs/tilted/production.json"
```

Repeat with `dense-shadow/v1` for the unevenly lit phone photo. Choose a
candidate before opening `dense-holdout/v1` and `dense-validation/v1`.
Use a fresh output for each. The first is a tilted page with controls;
the second changes the direction of the shadow and the printed numbers.
The layouts vary the order of neighbour sections, answer layout and blank
location. `--check-dense` rejects any unsafe proposal or missing supported
section on the mixed pages and checks a grid alone and a linked division.
Three separate divisions serve as a negative control: a false split fails;
abstention is reported. Use a fresh unseen variant for later tuning.

Inspect `pages[].reads` for each successful transcription in request order,
including any retries. Each contains normalized observations before agreement.
Only `pages[].actual` represents the reconciled result. For local photo
runs `provenance.pipeline.photo_suffixes` records the additional instructions
for each read. The prompt version identifies the shared base instructions.
Check every usable
row against the labels even when the ordered scorer cannot align rows.
See the [local experiment results](evidence/dense-worksheets.md).

### Automatic versions

The [production instructions](../backend/app/services/llm/prompts/worksheet_prompts.toml)
are shared by the reader and benchmark. A variant may override `initial`
or `reread`, add a `suffix`, or `append` an ordered list of suffix-only
variants. Use the benchmark prompt file for experiments.

Git records the edits. Each [Pydantic Evals experiment](https://pydantic.dev/docs/ai/api/pydantic_evals/dataset/)
is named for the provider, model and `prompt@<short hash>`. Its metadata
includes the code revision and full SHA-256 of the resolved initial text
and reread prefix. The enclosing report saves both texts, contexts, repair
suffix and generation settings. Editing a composed prompt's dependencies
changes its version automatically. No manual registry or version bump.
The earlier `openai-synthetic-trial/v1` artifacts remain historical evidence,
not compatible baselines for the unified runner.

## 1. Generate the corpus from the checkout

`worksheet-review/v2` generates 18 printable portrait sheets, each with 12–20
exercises and several task types. The [same recipes](../backend/app/benchmarks/worksheet/synthetic.py)
draw the pages and produce the labels in section and column reading order.
They cover inline and stacked arithmetic, missing-addend positions, remainders,
comparison and neighbour tasks, repeated printed tasks, blank and ambiguous
responses, superseded attempts, and adjacent, missing and unclear marks.
The wrong written answer `6` to `48 ÷ 6` is deliberate. Every page also includes
irrelevant content, such as a margin doodle, crossed-out scratch calculation,
loose digits, a worked example, a divider or faint marks. None is an exercise.
An actual place-value task is labeled excluded rather than ignored as decoration.
The recipes create synthetic pen marks, not samples of real handwriting.
Older `worksheet-review/v1` exports retain their original identity; do not
compare them with the expanded corpus.

These 18 sheets and 277 printed exercises are the entire benchmark. The CLI
generates and hashes all inputs and labels itself; no external image files,
labels or manifest are accepted. Keep run artifacts in an owner-only local
directory outside the checkout.

## 2. Save the baseline before running either hypothesis

Run from the checkout with the same local Ollama model and environment for all
three runs. The evaluator verifies the direct loopback `ollama` listener with
`lsof`; wildcard listeners and proxies are not accepted. `RUNS` below is an
absolute path outside Git. Use the same revision, locked environment and local
model installation when rerunning to check byte reproducibility.

```sh
export KNOWDOM_OLLAMA_MODEL=qwen3-vl:8b-instruct
export KNOWDOM_OLLAMA_PORT=11434
RUNS="$HOME/knowdom-worksheet-runs"
mkdir -m 700 -p "$RUNS"

uv run --locked knowdom worksheet-corpus --v2 \
  --output "$RUNS/baseline.json" --rationale 'Production baseline on the synthetic corpus'

uv run --locked knowdom worksheet-corpus --v2 \
  --output "$RUNS/marks.json" --baseline "$RUNS/baseline.json" \
  --prompt adjacent-marks --rationale 'Inspect the margin before assigning a mark'

uv run --locked knowdom worksheet-corpus --v2 \
  --output "$RUNS/final.json" --baseline "$RUNS/baseline.json" \
  --prompt literal-final --rationale 'Copy the last visible attempt or abstain'

uv run --locked knowdom worksheet-corpus-compare \
  --baseline "$RUNS/baseline.json" --candidate "$RUNS/marks.json" --report "$RUNS/marks.md"
```

Repeat the offline comparison for `final.json`. Reopening the saved reports
does not need image generation or Ollama. When
rebaselining, use a new output path, add `--predecessor "$RUNS/baseline.json"`
and explain why. Reuse that new baseline only for comparable candidates.

The CLI's `--v2` switch selects the `worksheet-review/v2` recipes. The
synthetic-only saved-run schema is version 3. It stores a dated report,
exact prompt pair and contexts, request options
and scope, runtime/model digest, package and platform versions (including the
native font and PNG libraries), code fingerprints,
taxonomy, original and prepared input hashes, labels, two scorer identities and
settings, sanitized reconciled evidence and counts, and the native Pydantic Evals
report with case IDs and scores. Knowdom sums row counts and points; the framework's
mean of per-page scores is not the corpus score. The report records only the model
identity Ollama exposes, not a guarantee of deterministic inference across builds
or hardware; temperature zero does not guarantee identical rereads. Run files and
Markdown reports are never overwritten. Missing cases, malformed/provider-failed
responses and incompatible saved artifacts cannot produce a comparison. A genuine
parser rejection or incomplete draft is a measured outcome, not a missing run.
If a page is unavailable or malformed even after normal provider retries, keep
the diagnostic run and rerun the whole benchmark to a fresh path after resolving
the failure. Do not splice case results across runs. An official failed
production attempt may be recorded with `--predecessor`; it cannot be used
as `--baseline` for a candidate.

## 3. Read both scores and the examples

Row alignment uses printed tasks and order, never handwritten answers or marks.
Repeated tasks remain separate. A lone plausible substitution between confirmed
positions is one detected but wrong task, not an invented row plus an omission.
Rather than guess in a disputed gap, the report marks the pairing unresolved and
withholds a ranking. Inspect that gap and escalate if the decision would change
the ranking. Do not change pairing to favor a candidate.

Accuracy uses 15/15/25/35/10 for detection, type, structure, answer and teacher
mark. Detection divides matches by reference rows plus extras; other dimensions
use the reference count. Omissions lose accuracy. Correct abstention incurs no
mistake points; abstention on legible ink loses accuracy. Severity is normalized
by reference count: 5 for an invented task, 3 for a usable wrong task or answer
including a confident guess on genuine ambiguity, counted once per row. Teacher
mark errors change only accuracy. Compare both metrics; a Pareto improvement
on synthetic sheets is neither evidence about authentic handwriting nor
grounds for automatic adoption.

For a different scoring policy pass `--scoring` with a JSON config on baseline
and candidate. The independent registries in
[`scoring.py`](../backend/app/benchmarks/worksheet/scoring.py)
identify each method; each configuration has its own version. A score or data
contract change needs new comparative evidence rather than relabeling old runs.
