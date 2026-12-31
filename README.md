# Knowdom

Knowdom aims to help children practise school mathematics independently and
prepare for tests with less daily supervision. Start with the [product vision](docs/01-product-vision.md)
and [five MVP user stories](docs/06-mvp-scope.md).

**[Open the GitHub dashboard](https://github.com/nonvisual/knowdom/issues/236)** for
the roadmap, decisions waiting for you, delivery queue, local demos and engineering health.

This is a gen-AI-first repository: agents write the code, a deterministic verification
layer decides what ships. The verification layer (lint-as-law, property-based testing,
TLA+ model checking, runtime verification with artifact review, tiered auto-merge) is a
product feature of this repo, not overhead. See [AGENTS.md](AGENTS.md) and
[docs/05-verification-charter.md](docs/05-verification-charter.md).

## Local development

For [private MVP checks](docs/verification/pilot.md#private-mvp-checks),
try synthetic data or your own identifier-free worksheet with a local model.
You can do this before setting up hosting or reviewing an EU provider.

Install `uv`, Node.js 22.13+ (LTS) with npm, and Docker with Compose v2.
The [temporary Pillow pin](docs/decisions/DEC-I186-pillow-pin.md) builds from
source. Install Git and the native build dependencies **before** `uv sync`:

- macOS: Xcode Command Line Tools and `brew install jpeg-turbo freetype webp pkgconf`.
- Ubuntu: `sudo apt-get install build-essential libjpeg-dev zlib1g-dev libwebp-dev libfreetype-dev pkg-config`.

From the repository root, install the locked dependencies and start Postgres:

```sh
uv sync --locked
npm ci --prefix frontend
uv run --locked knowdom db start
uv run --locked knowdom migrate upgrade
```

In three separate terminals, run one foreground process per terminal:

```sh
uv run --locked knowdom api
uv run --locked knowdom worker
uv run --locked knowdom frontend
```

Open [parent sign-in](http://127.0.0.1:5173/) or [tablet pairing](http://127.0.0.1:5173/kid).
On loopback, `knowdom frontend` enables both screens and proxies `/api/v1` by default.
To sign in, follow the synthetic parent and onboarding setup below, including
`KNOWDOM_SYNTHETIC_ONBOARDING=1` on the API. To see the bootstrap screen instead,
run `VITE_KNOWDOM_SYNTHETIC_ONBOARDING=0 uv run --locked knowdom frontend`.

The API listens on
<http://127.0.0.1:8000>; `/health` confirms the HTTP process is alive and
`/ready` returns 200 once Postgres and the required migrations are available.
A 503 reports `database_unavailable`, `migration_required`, or
`queue_schema_missing`. The worker exits nonzero if its startup preflight fails.
Local startup requires no OpenAI or external-mail credentials.

For an existing database, drain requests and stop all old API and worker
processes before running `uv run --locked knowdom migrate upgrade` from the new
release. Restart only API and worker versions that match the upgraded schema,
and verify `/ready` before resuming traffic. Readiness reports schema mismatches
but does not block other requests. Do not serve mixed versions: after migration
`0019_discarded_photo_retry`, a discarded upload and its replacement can share a
hash, which the old API cannot handle. If that retry history exists, downgrade
is refused. Keep the new schema and recover forward with compatible code; do
not restart the old release or delete history to force a downgrade.

### Worksheet vision (F-027)

Set `KNOWDOM_VISION_PROVIDER` in the worker environment or in a Git-ignored
`.env.vision.local` at the repository root. Restart the worker after changes:

```sh
uv run --locked --env-file .env.vision.local knowdom worker
```

- `local`: set `KNOWDOM_OLLAMA_MODEL` (for example `qwen3-vl:8b-instruct`).
- `remote`: set `KNOWDOM_REMOTE_VISION_ENDPOINT` to the full HTTPS URL ending
  in `/chat/completions`, `KNOWDOM_REMOTE_VISION_MODEL` to the model ID, and
  `KNOWDOM_REMOTE_VISION_SECRET_REF` to the **name** of the variable holding
  your API key. `KNOWDOM_REMOTE_VISION_MAX_COMPLETION_TOKENS` defaults to 16384
  per request. `KNOWDOM_REMOTE_VISION_TIMEOUT_SECONDS` sets the socket timeout
  (1–600 seconds, default 120). The model must accept inline images and strict JSON Schema
  responses with nested `anyOf`. The worker rereads the image for corroboration,
  so a successful extraction normally makes two requests, with at most six
  across three attempts per run (one and two seconds of backoff). A parent can
  retry a failed read while the photo is retained. Each retry starts a new run
  with the same upload and original expiry, and may incur additional charges.

See [`.env.example`](.env.example). Keep deployments on `local` until the
maintainer approves the hosted endpoint and project for EU processing,
retention, failover and spend. The operator controls the switch and credentials
through deployment settings and records the approval there. To roll back,
select `local`, restart the worker and remove the remote credential from its
environment. The [synthetic smoke command](docs/21-hosted-vision-smoke.md) has
separate settings and never handles uploads.

For synthetic extraction, start the worker with
`KNOWDOM_VISION_PROVIDER=fake uv run --locked knowdom worker`. It uses the
received-byte digest to match the pinned worksheet and stores the validated
draft. One hour after upload, the worker can no longer read the photo or
publish a draft. The cleanup sweep discards unreviewed uploads and removes
the temporary photo and draft. Use `uv run --locked knowdom local-photo-inbox`
to inspect the local ready and expiry notices. This does not send email or push.

The OpenAI adapter reads `KNOWDOM_OPENAI_VISION_ENDPOINT`,
`KNOWDOM_OPENAI_VISION_PROJECT`, `KNOWDOM_OPENAI_VISION_MODEL` and
`KNOWDOM_OPENAI_VISION_SECRET_REF` when `KNOWDOM_VISION_PROVIDER=openai`.
The secret reference names an environment variable that holds the project API key.
The EU Chat Completions endpoint, project, model and secret reference must
exactly match a route backed by independently reviewed evidence in the adapter.
The `openai` adapter's reviewed route list is empty. This restriction is
specific to that adapter.

### Try the local AI teacher

Use the [synthetic worksheet and pairing flow](docs/17-worksheet-practice.md).
The trial only runs with synthetic onboarding and local Postgres. No paid
accounts or API keys are needed.

```sh
# One-time, if not already listed by ollama list
ollama pull qwen3:4b-instruct-2507-q4_K_M

# Terminal 1: leave the separate vision listener running
OLLAMA_NO_CLOUD=1 OLLAMA_DEBUG=0 OLLAMA_HOST=127.0.0.1:11438 ollama serve

# Terminal 2: leave the three practice role processes running
uv run --locked knowdom ai-teacher-servers

# Terminal 3: local evaluations, no database or browser required
export KNOWDOM_OLLAMA_PORT=11438
uv run --locked knowdom test-ai-teacher
uv run --locked knowdom test-ai-teacher --suite roles
uv run --locked knowdom test-ai-teacher --suite strategies
uv run --locked knowdom test-ai-teacher --suite word-draft
```

Install `lsof` and make it available on `PATH`. The teacher checks for four
distinct, direct `ollama` listeners on `127.0.0.1`. Keep the vision listener
running even for practice-only evaluations and the pinned worksheet transcript.
Install `qwen3-vl:8b-instruct` before running the live vision scorecard or photo
flow.

For a disposable browser and database proof with real practice models and a
pinned worksheet transcript, run `uv run --locked knowdom e2e --flow F-012 --ai-teacher`.
The proof requires 12 model-origin items in a Fresh mission and in a
Reinforcement mission.
For the full photo-to-result flow with real vision, use an Ollama build
that supports Qwen3-VL (verified locally on `0.40.23`), run its separate
vision server, then run `uv run --locked knowdom e2e --flow F-001-m1 --ai-teacher`.

For the app, set `KNOWDOM_AI_TEACHER=1`, `KNOWDOM_SYNTHETIC_ONBOARDING=1`,
and `KNOWDOM_TEACHER_SYNTHETIC_FAMILY` to the ID of the disposable synthetic
family in both the API and worker, then restart them. The trial uses loopback
Postgres. Keep the frontend and worksheet worker running. Use
`KNOWDOM_VISION_PROVIDER=ollama` and `KNOWDOM_OLLAMA_PORT=11438` on the API
and worker to use the vision server above. The pinned fake worksheet also
works for practice-only testing. If you change the vision port, keep it
distinct from the role ports (`11435`, `11436`, `11437`).

Run `uv run --locked knowdom migrate upgrade` before starting the API and worker.
Set the same random `KNOWDOM_TEACHER_TRACE_KEY` (at least 32 characters) and
`KNOWDOM_AI_TEACHER=1` in both processes to join recent extraction traces.
Set `KNOWDOM_TEACHER_PREPARE=1` in both to enable the temporary background
pool for Fresh and Reinforcement. If the pool is empty, the role servers
are healthy and the practice context is unchanged, Start generates exercises
in the foreground. If a batch exists but its model bundle or practice context
doesn't match, Start rejects it and freezes verified templates for that mission.
When changing models, set the same new `KNOWDOM_TEACHER_RELEASE` in both
processes and use a newly prepared batch for the comparison.

For [local Langfuse](http://127.0.0.1:3300/), use a disposable synthetic project
accessible only to the local operator. Bind all published ports, including
object storage, to loopback. Set `KNOWDOM_TEACHER_LANGFUSE=1`
on the synthetic API and worker and append their output to separate files.
Supply `LANGFUSE_PROJECT_ID` and `LANGFUSE_SECRET_KEY` from the local project
only to the exporter:

```sh
uv run --locked knowdom ai-teacher-langfuse api.log worker.log --follow
# Inspect a specific publication trace from the terminal:
uv run --locked knowdom ai-teacher-traces api.log worker.log --trace TRACE_ID
```

Langfuse shows a timeline for each published mission, including recent linked
parsing and preparation. It distinguishes plan origin from item origin and
shows model versions, latency, usage and fallback reasons. `publish` with
`model_items:12` confirms a model-origin mission. Only explicitly marked
synthetic events from the last two hours are eligible. Upload a new synthetic
worksheet after enabling export. If the logs are rotated, restart the exporter
with the current files. The two-hour filter does not delete source logs or
Langfuse records. After verification, stop export, delete the disposable
project and its API, worker and provider logs, and verify removal.
For the disposable background-preparation browser proof,
add `KNOWDOM_TEACHER_PREPARE=1` to the `F-001-m1` command above.
The optional `division` smoke suite fails if the local division workflow has
to use templates. `word-draft` is an offline German and English semantic
experiment using synthetic stories; it has no child-facing publication path.

Remove `KNOWDOM_AI_TEACHER=1` and restart the API and worker to roll back to
the configured Fresh and Reinforcement recipes. Started missions keep their
frozen exercises.

The three practice roles use separate loopback processes but share the same
small weights by default. Override `KNOWDOM_TEACHER_MODEL`,
`KNOWDOM_GENERATOR_MODEL` or `KNOWDOM_REVIEWER_MODEL` to compare installed
models. Apply identical model and port overrides (`KNOWDOM_TEACHER_PORT`,
`KNOWDOM_GENERATOR_PORT`, `KNOWDOM_REVIEWER_PORT`) to the API and preparation
worker, then restart both. Use the same settings for the smoke command and
match the ports to the running role servers. See the [design and trial
limits](docs/19-ai-teacher.md).

### Worksheet parser release check

Before releasing parser changes, run the following from the candidate commit
for **each affected production provider**, using the deployment's model,
timeout and token settings. The command starts an isolated app, database and
production worker. Playwright creates a synthetic family, uploads a generated
16-row page, checks the exact answers (including errors) and confirms all rows.
The local run also uploads a tilted mixed page, checks all 30 written
answers and confirms the three deliberate mistakes. This adds two local
reads and leaves the hosted request budget unchanged. Fake providers are
rejected. No personal worksheet or existing database is used.

```sh
# Local: start the loopback Ollama server described below first.
KNOWDOM_VISION_PROVIDER=local KNOWDOM_OLLAMA_PORT=11435 \
  uv run --locked knowdom e2e --flow F-027-release

# Remote: use the approved worker environment described under Worksheet vision.
# Run only with explicit authorization for up to six paid calls.
KNOWDOM_ALLOW_PAID_WORKSHEET_PROOF=1 \
  uv run --locked --env-file .env.vision.local knowdom e2e --flow F-027-release
```

Docker Compose is the default. On a model host with native PostgreSQL and
`initdb` and `pg_ctl` on PATH, set `KNOWDOM_E2E_NATIVE_POSTGRES=1` to create
a temporary password-protected loopback cluster instead. Do not pass keys to
the frontend or upload raw logs. Attach the candidate SHA, provider, model,
non-secret limits, time to confirmation, and fresh screenshot and video from
`frontend/test-results/F-027-release/` to the release review. A failed or
missing run blocks release. This operator-run check complements the synthetic
corpus comparison and the deterministic PR tests.

### Real local worksheet extraction (opt-in)

Use an Ollama release that supports `qwen3-vl:8b-instruct`, with cloud features
disabled. Start the server on loopback, and pull the model before running the
test. No hosted credentials are needed.

```sh
# Terminal 1 (use a free port if Ollama is already running on 11434)
OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11435 ollama serve

# Terminal 2, from the repository root
OLLAMA_HOST=127.0.0.1:11435 ollama pull qwen3-vl:8b-instruct
KNOWDOM_OLLAMA_PORT=11435 uv run --locked knowdom e2e --flow F-027-ollama
```

For manual testing see the [worksheet-to-practice flow](docs/17-worksheet-practice.md).
The flow starts an isolated app and worker and signs in as a synthetic parent.
A blank PNG must produce no review draft. After discarding it, the parent
uploads the [pinned synthetic worksheet](docs/fixtures/m1-a4-single-error/worksheet.png).
The review must show `47 + 28 = 65` and the teacher's incorrect mark. The flow
then uploads a synthetic sheet with all three inline addition blank positions
and checks that both handwritten addends appear separately from the printed
tasks. A missing model, failed extraction, or different transcription fails
the test. The local Ollama worker accepts custom, identifier-free test pages
(up to 64 attempted calculations). Only the deterministic fake matches fixture
pixels. The fake remains in use for the deterministic browser flows.

The local Ollama adapter uses a second read to check a candidate transcription
for disagreement before confirmation, including on single-row pages. This extra
vision call also applies when the AI teacher is disabled.

The command prints the Ollama version, model tag, and digest. Record those
alongside `git rev-parse HEAD`, the test result, and the cropped screenshots
`ollama-rejected-photo.png` and `ollama-worksheet-review.png` in
`frontend/test-results/F-027-ollama/`.
For a manual synthetic run, set `KNOWDOM_VISION_PROVIDER=ollama` on the worker.
Both flows accept `KNOWDOM_OLLAMA_MODEL` (default `qwen3-vl:8b-instruct`) and
`KNOWDOM_OLLAMA_PORT` (default `11434`).

To benchmark the [approved handwritten example](docs/fixtures/f027-handwritten-example2/)
with the same local setup, run:

```sh
KNOWDOM_OLLAMA_PORT=11435 uv run --locked knowdom compare-worksheet
```

The command sends the full page through the same multi-row extraction as the
worker. It scores only the 16 inline calculations in Part 6, matching rows by
operation and printed operands. It compares the written answers and visible
marks, not arithmetic correctness. It prints exact-match totals and exits
nonzero on invalid extraction, missing or duplicate matches, or differences.
This live benchmark is opt-in and does not run in CI.

Run `KNOWDOM_OLLAMA_PORT=11435 uv run --locked knowdom compare-worksheet --suite comparisons`
for the synthetic comparison holdout. It reports missed and falsely supported
rows even when coverage was marked incomplete.

For new worksheet parser prompt experiments, use the [saved 18-page synthetic baseline
workflow](docs/worksheet-parser-evaluation.md). It generates the worksheets and
labels from the checkout. Configure [models](benchmarks/worksheet/models.toml)
and [prompt variants](benchmarks/worksheet/prompts.toml) independently.

To reproduce the legacy five-photo evaluation, run the original private
corpus format against external images and labels:

```sh
KNOWDOM_OLLAMA_PORT=11435 uv run --locked knowdom worksheet-corpus \
  --images "$HOME/Documents/worksheets" \
  --labels "$HOME/Documents/worksheet-eval-v1/labels.json" \
  --output "$HOME/Documents/worksheet-eval-v1/run-01" \
  --split tune --prompt baseline --prompt balanced --prompt literal --prompt anchored
```

Use identifier-free photos, filenames and labels; remove names and other
identifiers before evaluation. Keep inputs and reports outside Git in a private,
local directory. Terminal output uses page numbers and aggregate counts, not
paths or transcriptions. Reports use owner-only file permissions and include
the filenames, transcriptions from each read, counts, timing, model identity,
and image, label and prompt hashes. Do not upload raw reports to a PR, CI or
shared storage; share only reviewed aggregate results. Use a new private output
directory for each run. After choosing a prompt on `tune`, use `--split holdout` with that
prompt and the baseline. See the [five-photo evaluation](docs/worksheet-eval-155.md)
for the model, prompt versions, and results behind the selected local prompt.

Compare saved reports locally without rerunning inference:

```sh
uv run --locked knowdom worksheet-corpus-compare \
  --baseline "$HOME/Documents/worksheet-eval-v1/run-01/holdout-baseline.json" \
  --candidate "$HOME/Documents/worksheet-eval-v1/run-01/holdout-anchored.json"
```

Use the same labels, split, images, Ollama version, and model tag and digest.
Prompt hashes can differ. The command checks these inputs and the report counters,
then prints only aggregate metrics and summed page latency with signed
candidate-minus-baseline deltas. A worse quality, safety, or extraction outcome
on any paired page is counted by metric, even when the totals improve. Latency is
informational, not a gate. Exit status: `0` no flagged regression, `1` regression
(summary still printed), `2` invalid arguments or incomparable reports. Keep raw
reports private and review the summary before sharing it.

Labels are a JSON object with `version: 1` and `pages` keyed by filenames.
For example:

```json
{
  "version": 1,
  "pages": {
    "sample.png": {
      "split": "tune",
      "rows": [
        ["addition", [42, 36], "77", "incorrect"],
        ["compare", [1000, 1000], "="],
        ["neighbour", [3467, 100], "3400|3500"],
        ["neighbour", [3467, 1000], null]
      ]
    }
  }
}
```

Record written answers, even when wrong. Use `null` for blank, ambiguous or
incomplete answers that must not reach practice. Use an empty `rows` list for
a page with no supported work. The fourth field is optional and defaults to
`unmarked`. Use distinct printed task identities within each page in this
corpus format; the synthetic holdout covers repeated tasks separately.

### Local progress summaries (F-003)

The worker defaults to `KNOWDOM_SUMMARY_PROVIDER=ollama` for parent progress,
even when worksheet extraction is disabled or uses `fake`. Ollama ranks
verified observations; it cannot write the displayed text or change practice
results. If the model or service is unavailable, or its selection is invalid,
the worker saves the default template order. Set
`KNOWDOM_SUMMARY_PROVIDER=templates` on the worker to opt out of summary model
calls without changing worksheet extraction.

Set `KNOWDOM_SUMMARY_MODEL` on the worker to choose a local model independently
of `KNOWDOM_OLLAMA_MODEL`. If unset, summaries use `KNOWDOM_OLLAMA_MODEL` or the
default `qwen3-vl:8b-instruct`. Both features connect only to `127.0.0.1` and
share `KNOWDOM_OLLAMA_PORT` (default `11434`). Use a locally installed model
with Ollama cloud features disabled.

With Ollama running, verify the live summary worker on isolated Postgres and
synthetic practice only:

```sh
KNOWDOM_OLLAMA_PORT=11435 KNOWDOM_SUMMARY_MODEL=qwen3-vl:8b-instruct \
  uv run --locked knowdom test-summary-ollama
```

The command reports the model tag, digest, Ollama version, selected indices and
the saved ordering; it fails if the worker only saves template ordering. The
F-003 Playwright flow still uses `templates`. See the [progress API, cache and
retention contract](docs/18-parent-dashboard.md#progress-api-and-data-lifecycle).

### Full synthetic M1 journey

With the same local Ollama server running, use:

```sh
git rev-parse HEAD
KNOWDOM_OLLAMA_PORT=11435 uv run --locked knowdom e2e --flow F-001-m1
```

The command seeds an isolated Postgres volume and a synthetic parent. Playwright
retakes the pinned photo, checks the transcription and confirms it, then finishes
practice with a retry, a report and a reward. The worker must call Ollama and
must never call the fake. Keep the parent tab open: it holds the worksheet link.
The driver restarts Postgres, the API and worker, reloads that tab, and checks the
result against the family export. It also checks access from a second family and
erases the first family's records before removing the isolated stack.

Use the **command exit status**, not just the Playwright result: export, erasure
and model identity checks run last. Record the SHA, model tag, digest and outcome
with the reviewed screenshots and parent and tablet videos from
`frontend/test-results/F-001-m1/`. Run `uv run --locked knowdom test-postgres`
for the separate concurrency, expiry and late-worker checks.

The database listens on `127.0.0.1:55432` by default. See
[`.env.example`](.env.example) for overrides. API and worker both use
`KNOWDOM_DATABASE_URL`, read independently from their own environments; point both
at the same database for a local stack. Set `KNOWDOM_POSTGRES_PORT` in the shell
running Compose and all database clients if you change the default port.

Stop the foreground services with Ctrl+C, then run `uv run --locked knowdom db stop`.
This removes the database container and keeps its named volume. Running `db start`
again from the same checkout reuses that data. Migrations run explicitly through
`knowdom migrate`; `migrate downgrade` rolls back to base and **deletes queue,
parent auth, onboarding and ledger data**. Use it only on a disposable database. When upgrading
Procrastinate, preserve the schema used by revision `0002_queue` and add a new
revision for the upstream schema changes.

### Synthetic parent sign-in (F-005/F-010)

After migrating local Postgres, provision a test parent and start the API with
a local signing key. The provisioner requires an interactive password prompt
and an email ending in `.test`, and prints the new family ID.

```sh
uv run --locked knowdom local-parent parent@example.test
export KNOWDOM_PARENT_AUTH_KEY="$(openssl rand -hex 32)"
uv run --locked knowdom api
```

Keep the same signing key in the API environment across restarts if you want
existing access tokens to remain valid. With no key, the bootstrap API starts
but authentication is disabled. Local sign-in uses no external credentials
or email delivery. Keep the synthetic stack on the default loopback addresses.

Under `/api/v1`:

| Route | Request and result |
| --- | --- |
| `POST /auth/login` | JSON `email` and `password`; returns a bearer access token and a refresh token. |
| `POST /auth/refresh` | JSON `refresh_token`; returns a fresh pair. Replace the old refresh token and serialize refresh attempts. Reuse revokes the whole session. |
| `POST /auth/logout` | Bearer access token; revokes the stored session and returns `204`. |
| `GET /families/{family_id}` | Bearer access token; returns `family_id` for the parent's own family. |

Access tokens last up to 15 minutes. A session expires seven days after
sign-in regardless of refresh. Protected routes use `401` for invalid or
missing credentials, `403` for the wrong role, and identical `404` responses
for foreign and absent families.

### Synthetic family onboarding (F-005)

After provisioning a synthetic parent as above, start the API with
`KNOWDOM_SYNTHETIC_ONBOARDING=1` and the existing signing key. In another terminal,
run `uv run --locked knowdom frontend` and open
the loopback URL printed by Vite. If the API uses a non-default port, set
`KNOWDOM_API_PORT` in both terminals. Sign in with the synthetic parent account.
The tab remembers the short-lived access token until it expires. This consent
applies only to synthetic test data; onboarding continues to the first-photo prompt.

Both routes require the parent's bearer access token and use only its family:

| Route | Request and result |
| --- | --- |
| `GET /api/v1/parent/onboarding` | Returns `pending` or the committed `photo_prompt` state, including kid ID, approved name ID, and consent version and timestamp. |
| `POST /api/v1/parent/onboarding` | Send a UUID `Idempotency-Key` header and JSON `kingdom_name`, `consent: true`, and `consent_version: 1`. The valid name IDs are `amber-castle`, `cloudwood`, and `silver-grove`. Returns `photo_prompt` once the profile, consent and starter grant commit. Invalid input returns `422`; repeating the approved input returns the same committed result, and changing the name after completion returns `409`. |

### Synthetic tablet pairing and child sign-in (F-005/F-010)

Open **Set up a tablet** in the parent's first-photo prompt. Save a four-digit
PIN, create a pairing code, and enter it at `/kid` in a separate tablet browser
profile. The local browser slice uses separate profiles on loopback. The code
expires after 10 minutes and can be used once; issuing a new code replaces any
unused one. On subsequent visits the child chooses their profile and enters
their PIN. The pairing is remembered for 30 days after the last successful
unlock. The child can lock the session without removing the pairing, and the
server enforces a 15-minute inactivity timeout and a one-hour overall limit.
Practice is a separate slice. See [DEC-018](docs/09-decision-log.md#dec-018--remember-the-tablet-lock-the-child-session)
for the PIN cooldown and production limits.

Routes below are relative to `/api/v1`. Parent mutations require the existing
bearer access token. Tablet mutations require `X-Knowdom-Tablet: 1` from the
same-origin frontend. Tablet and child-session credentials travel only in
separate Secure, HttpOnly, SameSite=Strict cookies.

| Route | Request and result |
| --- | --- |
| `PUT /parent/kid-pin` | JSON `pin` (four ASCII digits as a string); `204` on setup, `409 pin_already_set` if already configured. |
| `POST /parent/tablet-pairing` | Returns `code` and `expires_at`; `404` without a consented profile with a PIN. |
| `POST /kid/tablet` | JSON `code`; `204` with the tablet cookie, or `401` if invalid, expired or consumed. |
| `POST /kid/unlock` | JSON `pin`; starts a child session or returns `401 pairing_required`, `401 invalid_pin`, or `429 pin_locked`. |
| `GET /kid/session` | Returns `unpaired`, `locked`, or `unlocked`; includes child ID and session deadline only while unlocked. Checking status does not extend the session. |
| `POST /kid/lock` | `204`; revokes the active child session without clearing the pairing. |

### Synthetic photo uploads and backups (F-001/F-026)

From the first-photo prompt, take or select a JPEG, PNG, or WebP of a synthetic
worksheet. The browser prepares the final preview locally without camera metadata.
Retake the photo or stop if the page is incomplete, illegible, or shows identifying
details. Approving and uploading sends the exact image shown in the preview.

The local synthetic API accepts `POST /api/v1/kids/{kid_id}/documents` with the
parent's bearer token, a UUID `Idempotency-Key`, and a single PNG or WebP image in
the request body (`Content-Type: image/png` or `image/webp`). `X-Photo-Attestation: 1`
means the parent approved this exact final image as identifier-free, with all
relevant work and marks legible. The server verifies the image format, limits the
body to 10 MiB and the decoded image to 16 megapixels, and stores only sanitized
bytes.

- A fresh key returns `202` with new document and photo IDs when the family has
  no reservation for those bytes, including after a manual discard or expiry
  sweep commits. Reaching the expiry deadline alone does not release the hash.
- A fresh key for the same bytes returns `409 duplicate_photo` while an upload
  is active (including before the expiry sweep commits) or confirmed, even after
  the confirmed upload's temporary payload is deleted.
- The same key and bytes replay that key's original status and body (`202` or
  `409 duplicate_photo`), even after discard and replacement. Reusing the key
  with different valid image bytes returns `409 idempotency_conflict`.

Use the local Compose database's logical backup command:

```sh
uv run --locked knowdom db backup > knowdom-local.dump
```

The custom-format dump keeps metadata and excludes temporary photo and draft
payloads. In-flight photos have no payload after restore and cannot resume extraction. Restore into an
empty database with `pg_restore`. Physical volume snapshots, base backups and WAL
archives can still contain the bytes; keep this synthetic database out of those
backups. To remove photos from an older logical dump, restore into an isolated
database, re-dump excluding `public.temporary_photo_bytes` and any
`public.temporary_photo_drafts` with `--exclude-table-data`, verify
the replacement, and retire the original dump and its copies.

### Verification

From a checkout, run `uv run --locked knowdom context --issue 152` to get a
read-only issue briefing pinned to local `HEAD`. It needs `gh` with read access to
this repository. See [issue briefing handoffs](docs/11-autonomous-development.md#reuse-the-issue-briefing)
for how to share and refresh it.

Run `uv run --locked knowdom check` for the fast gate: Python and frontend lint,
architecture rules, strict type checks, frontend API type drift and locale key
checks, source hygiene, unit and property tests, and a frontend build. It prints its
duration, warns at 40 seconds and fails at 90 seconds. Failed checks block
at any duration. GitHub Actions publishes stage and total timings in the job
summary and retains a `fast-check-timing` artifact for each attempt.

Local `check` and `e2e` default to `--output summary`: look for timed outcomes,
skips, bounded failure diagnostics, and evidence paths. The printed `cat`
commands open complete stdout/stderr logs for that invocation, stored in a
private directory in the system temp area until local cleanup. Search those logs
by test or step before reading them in full. Use `--output full` for a live,
unfiltered transcript instead. CI defaults to full output; either explicit flag
overrides the default. Neither mode changes the gates or their exit codes.

`uv run --locked knowdom test` runs the Python and frontend suites without lint
or build checks. Both commands run Hypothesis and fast-check with 25 examples per
property and a printed seed (23 by default). To replay CI's seed locally, run
`uv run --locked knowdom test --seed 237`. CI compares sample fingerprints across
the fast gate and a replay at that seed. Use `frozen_clock(instant)` and inject
`random.Random(seed)` to make time and randomness explicit in Python tests.

Run `uv run --locked knowdom verify-exercise --suite all` to check the A4
column-addition template against the reviewed worksheet and exercise examples.
The suite also checks 1,000 seeded practice blocks against the draft schema,
taxonomy bounds, and an independent exact-arithmetic answer oracle.

Install Chromium with `npm --prefix frontend exec -- playwright install chromium`
and run `uv run --locked knowdom e2e --flow smoke` for the synthetic browser smoke
or `--flow F-029` for the locale flow. `--flow F-001`, `--flow F-005`, and
`--flow F-010` run photo approval, onboarding, and tablet sign-in respectively
with their own local frontend, API, Postgres and synthetic parent.
F-001 and F-010 disable traces; F-010 uses selected
screenshots and masked inputs to keep credentials out of visual evidence.
Console errors and uncaught page exceptions fail the run. Recordings and failure
traces, screenshots, and DOM snapshots are in `frontend/test-results/<flow>/`;
the HTML report is in `frontend/playwright-report/<flow>/`. The summary checks
nonempty test attachments and the HTML report separately. A directory containing
only Playwright bookkeeping, empty files, or unchanged attachments is not evidence
from the current run. Run
`uv run --locked knowdom check-fixtures browser` to prove the deliberate
console error and unhandled rejection fail and leave the expected artifacts.
The CI Tests job publishes the browser evidence for the tested commit.

Run `uv run --locked knowdom api-types` after changing the FastAPI schema to
regenerate the frontend API types. The bootstrap page uses German by default;
append `?lang=en` to preview English. Math notation stays German in both.

Run `uv run --locked knowdom audit` with `gitleaks` (8.30.1) and `osv-scanner`
(2.7.1) on `PATH` to scan Git history for secrets and both lockfiles for known
vulnerabilities. CI runs this as a separate job; the vulnerability lookup needs
network access.

Run `uv run --locked knowdom check-fixtures fast` or `uv run --locked knowdom
check-fixtures audit` to reproduce the isolated failing cases exercised by CI.

Run `uv run --locked knowdom smoke` to exercise credential-free
startup, migration round trip, failure reporting, graceful shutdown, and persisted
data after restart. The smoke uses its own Compose project, ports, and volume and
removes those resources afterward.

Run `uv run --locked knowdom test-postgres` to prove concurrent writes contend on
a real Postgres constraint, test data is isolated, and parent authentication enforces
family scope, token expiry, logout, and refresh replay even under concurrency.
It also tests racing tablet pairing claims, PIN lockout across tablets, idle
and absolute expiry, next-day unlock, and child role and family isolation.
The `isolated_postgres()`
context manager starts a disposable Compose project with its own loopback port
and volume, applies migrations, and removes the project and volume on exit.
It ignores the developer database configuration.

## Documentation index

For current app behavior see [worksheet practice](docs/17-worksheet-practice.md)
and the [parent dashboard](docs/18-parent-dashboard.md). The running app
still requires a confirmed photo before first practice.

| Doc | Contents |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Rules for AI coding agents. The codebase is the largest prompt; this file is its grammar. |
| [docs/01-product-vision.md](docs/01-product-vision.md) | Family goals and product priorities. |
| [docs/02-feature-map.md](docs/02-feature-map.md) | Every user-facing feature with a stable ID. Shared vocabulary for code, tests, and agents. |
| [docs/03-system-design.md](docs/03-system-design.md) | Proposed school-aligned tutor and [local feasibility results](docs/tutor-feasibility.md). |
| [docs/delivery-plan.md](docs/delivery-plan.md) | First working lesson, migration steps and how to judge the family trial. |
| [docs/04-statecharts.md](docs/04-statecharts.md) | User-visible state machines: mission loop, artifact pipeline, economy ledger, verdict disputes. |
| [docs/05-verification-charter.md](docs/05-verification-charter.md) | The verification layer: static gates, PBT catalog, runtime verification, TLA+ targets, CI auto-merge tiers, revert-rate north star. |
| [docs/06-mvp-scope.md](docs/06-mvp-scope.md) | MVP-1 through MVP-5, family outcomes and pilot safeguards. |
| [docs/07-curriculum-taxonomy.md](docs/07-curriculum-taxonomy.md) | The frozen grade-4 math topic ontology: schema, versioning, seed outline, Zahlenraum constraints. |
| [docs/09-decision-log.md](docs/09-decision-log.md) | Human-owned, high-impact decisions and their rationale. |
| [docs/10-pr-review-agent.md](docs/10-pr-review-agent.md) | Read-only PR review process, evidence requirements, verdicts, and escalation triggers. |
| [docs/18-review-controller.md](docs/18-review-controller.md) | Automatic post-CI review, isolated reviewer setup and live activation checks. |
| [docs/11-autonomous-development.md](docs/11-autonomous-development.md) | Issue-to-PR workflow, [milestone authorization and resume](docs/11-autonomous-development.md#milestone-runs-dec-039), and protected merge prerequisites. |
| [docs/15-staged-answers.md](docs/15-staged-answers.md) | Proposed F-013 guided input for partial quotients and a final answer. |
| [docs/16-m2-mathematics.md](docs/16-m2-mathematics.md) | M2 mathematics backlog, methods, progression and coverage evidence. |

## Stack (decided in docs/03)

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Postgres (local for development; self-hosted for the pilot), uv
- **Frontend:** TypeScript, React SPA (Vite), i18n-first with German as default locale
- **Verification:** ruff + mypy strict + import-linter + custom AST checks, Hypothesis and
  fast-check (PBT), Playwright (CDP) runtime verification, TLA+ / TLC in CI, custom
  `knowdom` CLI driver
- **Hosted pilot target:** OVHcloud VPS-1 (Germany) with separate private Scaleway Paris buckets for temporary worksheets and encrypted database backups. [Design and pre-launch checks](docs/03-system-design.md#hosting-retention-and-recovery-f-001f-026)

## License

Code, documentation, and data in this repository are licensed under
[AGPL-3.0](LICENSE). Copyright (c) 2026 Vladimir Fux. As the sole copyright
holder, the project owner may relicense future versions; contributions are
accepted under the repository license.

## Conventions

Conventional commits (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`), no emojis,
issue references in commits. Agents and humans follow [AGENTS.md](AGENTS.md).
