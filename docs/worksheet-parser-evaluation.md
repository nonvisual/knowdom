# Worksheet parser evaluation (F-002/F-027)

Use [#182](https://github.com/nonvisual/knowdom/issues/182) and
[DEC-I182](decisions/DEC-I182-parser-evaluation.md) to decide what to test.
[Pydantic Evals](decisions/DEC-I182-pydantic-evals.md) runs the cases locally
and scores them one at a time. It receives only opaque page IDs, not image
bytes, file paths or row transcriptions. Tracing is suppressed.
This workflow never changes the app's prompts. Do not run it in CI or use a
hosted provider. The previous corpus runner and its JSON comparator still work
as before; their historical `baseline` preset is **not** the production prompt.

See the [saved production-prompt synthetic run](evidence/worksheet-review-v2/README.md)
for a provisional benchmark and its limitations.

## 1. Prepare the corpus locally

`worksheet-review/v2` generates 18 printable portrait sheets, each with 12–20
exercises and several task types. The [same recipes](../backend/app/worksheet_corpus_synthetic.py)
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

The maintainer must prepare two additional full-page, identifier-free PNG or
WebP inputs. **Do not use family uploads by default.** Check each page against
its full set of labels yourself; the software checks the pinned bytes, not the
photographs' authenticity, the accuracy of the labels, or consent. A partial
reference from an old benchmark does not count. Keep inputs and reports local,
outside the checkout, outside synced storage and owner-only. Never upload
them to a PR or CI. Follow existing privacy and retention rules.

Create `authentic-01.png` and `authentic-02.png` (or `.webp`) plus
`authentic-01.labels.json` and `authentic-02.labels.json`. Use reading order,
down each column before moving right, and include each occurrence of repeated
printed tasks. Review every printed exercise and mark, including absent marks,
before setting the manifest flags. Example label syntax, using synthetic numbers:

```json
{
  "version": 1,
  "coverage": "complete",
  "rows": [
    {"kind":"division","numbers":[48,6],"layout":"inline","blank":"result","answer":"6","mark":"incorrect"},
    {"kind":"addition","numbers":[64,21],"layout":"inline","blank":"result","answer":null,"answer_status":"ambiguous"},
    {"kind":"compare_natural","numbers":[13,15],"answer":"<","mark":"unmarked"},
    {"kind":"neighbouring_multiples","numbers":[4320,100],"answer":"4300|?","answer_status":"ambiguous"},
    {"kind":"excluded","numbers":[],"answer_status":"excluded","mark":null}
  ]
}
```

For a blank response set `answer_status` to `blank`. For a clearly overridden
attempt label only the uncrossed final response; use `ambiguous` if the final
ink is genuinely unclear. Mark values are `correct`, `incorrect`, `unmarked`
and `uncertain`. Arithmetic uses `inline` or `column`, with blank position
`result`, `first_addend` or `second_addend`; missing addends list the printed
addend followed by the printed total. Use `qRr` for written division remainders.
In a partially legible neighbour pair use `?` for the blank or unclear side.
Use `coverage: incomplete` for an actual partial page and label the intact
exercises. Excluded rows are inventoried but never usable.

Create an owner-only `manifest.json`. For each slot use the SHA-256 digest of
each exact file (for example, with `shasum -a 256`), not the digest of a path
or of a re-saved copy. Set `attestation` to `true` only after verifying that
the corresponding exact image and labels are approved for this local purpose,
identifier-free and complete for the reviewed page. These are placeholders:

```json
{
  "version": 1,
  "authentic_01": {
    "media_type": "image/png",
    "image_sha256": "<64 lowercase hex digits>",
    "labels_sha256": "<64 lowercase hex digits>",
    "attestation": true
  },
  "authentic_02": {
    "media_type": "image/png",
    "image_sha256": "<64 lowercase hex digits>",
    "labels_sha256": "<64 lowercase hex digits>",
    "attestation": true
  }
}
```

## 2. Save the baseline before running either hypothesis

Run from the checkout with the same local Ollama model and environment for all
three runs. The evaluator verifies the direct loopback `ollama` listener with
`lsof`; wildcard listeners and proxies are not accepted. Use an owner-only directory (`chmod 700`) and owner-only inputs
(`chmod 600`). `AUTH` and `RUNS` below are absolute local directories outside Git.

```sh
uv run --locked knowdom worksheet-corpus --v2 --authentic "$AUTH" \
  --output "$RUNS/baseline.json" --rationale 'First full production baseline'

uv run --locked knowdom worksheet-corpus --v2 --authentic "$AUTH" \
  --output "$RUNS/marks.json" --baseline "$RUNS/baseline.json" \
  --prompt adjacent-marks --rationale 'Inspect the margin before assigning a mark'

uv run --locked knowdom worksheet-corpus --v2 --authentic "$AUTH" \
  --output "$RUNS/final.json" --baseline "$RUNS/baseline.json" \
  --prompt literal-final --rationale 'Copy the last visible attempt or abstain'

uv run --locked knowdom worksheet-corpus-compare \
  --baseline "$RUNS/baseline.json" --candidate "$RUNS/marks.json" --report "$RUNS/marks.md"
```

Repeat the offline comparison for `final.json`. The Markdown report is private.
Reopen from the saved files; neither the photos nor Ollama is needed. When
rebaselining, use a new output path, add `--predecessor "$RUNS/baseline.json"`
and explain why. Reuse that new baseline only for comparable candidates.

Version 2 stores a dated report, exact prompt pair and contexts, request options
and scope, runtime/model digest, package and platform versions, code fingerprints,
taxonomy, original and prepared input hashes, labels, two scorer identities and
settings, sanitized reconciled evidence and counts, and the native Pydantic Evals
report with case IDs and scores. Knowdom sums row counts and points; the framework's
mean of per-page scores is not the corpus score. The report records only the model
identity Ollama exposes, not a guarantee of deterministic inference across builds
or hardware; temperature zero does not guarantee identical rereads. Run files and
Markdown reports are never overwritten. Missing cases, malformed/provider-failed
responses and incompatible saved artifacts cannot produce a comparison. A genuine
parser rejection or incomplete draft is a measured outcome, not a missing run.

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
mark errors change only accuracy. Compare both metrics and both groups; a Pareto
improvement on the corpus is not grounds for automatic adoption.

For a different scoring policy pass `--scoring` with a JSON config on baseline
and candidate. The independent registries in
[`worksheet_corpus_scoring.py`](../backend/app/worksheet_corpus_scoring.py)
identify each method; each configuration has its own version. A score or data
contract change needs new comparative evidence rather than relabeling old runs.
