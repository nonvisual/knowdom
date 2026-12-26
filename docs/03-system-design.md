# System Design

Engineering reference for the worksheet-based app. [MVP-1 to MVP-5](06-mvp-scope.md)
define the product direction. The diagram shows the [hosted pilot target](#hosted-pilot-f-001f-026),
not a live deployment. See [pilot safeguards](verification/pilot.md) for rollout gates.

## Context

```mermaid
flowchart LR
  subgraph Clients
    P[Parent phone - photo review, signals, weekly digest]
    K[Kid tablet - missions, kingdom]
  end
  subgraph OVHcloud Germany VPS-1
  SPA[React SPA]
  API[FastAPI]
  W[Worker - procrastinate on Postgres]
  Q[(Postgres)]
  V[SymPy verifier - in-process]
  end
  LLMP[LLM provider port - EU region]
  subgraph Scaleway Paris
    PH[Private temporary photos and drafts]
    B[Private encrypted backups]
  end
  Q -->|Filtered logical export| B
  API --> PH
  P --> SPA --> API
  K --> SPA
  API --> Q
  API --> W
  W --> PH
  W --> LLMP
  W --> V
  V --> Q
```

The photo bytes live only for the extraction window (F-026). Everything downstream of
parent confirmation is derived structured data.

## Decisions (ADRs)

### ADR-001 — Stack: Python FastAPI backend + TypeScript React SPA

**Decision.** Split-stack monorepo: `backend/` (Python 3.12, FastAPI, SQLAlchemy 2,
Pydantic, uv) and `frontend/` (Vite + React + TypeScript SPA).

**Rationale.** The trust anchor of the product is the exercise verifier and the grading
core. The strongest ecosystem for exact symbolic math (SymPy), strict schema validation
(Pydantic), and property-based testing (Hypothesis) is Python — and it is the stack this
team runs in production today. The frontend is a bounded SPA where the Tan-style lint
machinery (ESLint, strict tsc, fast-check, Playwright/CDP) fully applies. A single
TypeScript codebase was considered and rejected because the deterministic math trust
anchor would depend on weaker JS math tooling, and splitting the verifier into a
side-service would put a network hop in the most safety-critical path.

**Revisit if.** Frontend logic grows beyond CRUD + rendering (then consider
server-driven UI), or a TS-first team joins.

### ADR-002 — LLM boundary: one module, provider port, EU inference

**Decision.** All model interaction lives in `backend/app/services/llm/` behind a
`ModelProvider` port with six tiered capabilities (only extraction is needed for the
first pilot): `vision_extractor` (photo ->
structured draft, cheapest *legal* vision-capable tier), `exercise_drafter` (topic +
constraints -> batched exercise drafts, budget text tier), `dispute_triage` (upheld
disputes -> close-vs-escalate classification; classification-only — the close or
escalate transition is executed by the deterministic pipeline consuming the
classification, the model never writes state), `practice_reflector` (kid history -> next-plan proposal; validated
against closed-set topics, DAG relevance, and workload caps before influencing any
mission), `weekly_digest` (validated structured snapshot -> locale-matched narrative
prose; figures are templated deterministically, the model never emits numbers), and
`reward_tuner` (kid mastery state -> proposed RewardPolicy adjustments; proposals
only, applied exclusively through the deterministic bounds validator; deferred to
post-pilot — v1 ships the default policy). Every response crosses a
strict Pydantic schema with bounded field lengths; malformed output triggers a bounded
repair-retry, then failure. Provider selection criteria, in priority order: (1) EU-region
inference with a verified provider and processing route (zero-data-retention alone
does not qualify), (2) extraction quality on independently labeled documents at pipeline
resolution (bake-off), (3) structured/JSON output, prompt caching, and budget-tier
pricing. No provider SDK import outside the boundary (import-linter + AST check). See
ADR-008 for the cost architecture.

**M1 provider configuration (DEC-009).** Implement the `vision_extractor`
with an OpenAI API adapter selected by configuration (`provider`, model ID,
credential and approved endpoint/region), not hardcoded in extraction,
scheduling or grading. Keep the deterministic fake adapter for E2E and
recordings. A different provider needs a port-compatible adapter; a model
switch requires schema, quality and safety checks, not just changing a name.
Never invoke the live adapter with a schoolwork image until its configured
OpenAI processing route is verified to satisfy the EU-region requirement.
M1 provider acceptance requires one live, identifier-free **synthetic**
extraction smoke test through that route and strict schema boundary. Local
synthetic fake-provider tests remain runnable without credentials; they
cannot replace that separate live-provider acceptance or authorize
real-family photos. M1 uses parameterized,
verified exercise templates rather than LLM exercise drafting.

For the deployed worksheet worker, [DEC-I173](decisions/DEC-I173-deployment-owned-provider.md)
adds a configuration switch between Ollama and a compatible Chat Completions
endpoint. The deployment operator records route and spending approval outside
the app, as described in the [worker setup](../README.md#worksheet-vision-f-027).
This does not change the named OpenAI adapter's reviewed-route gate.

**Rationale.** LLM output is untrusted input (AGENTS.md rule 1); photographs of
worksheets are an adversarial surface (a kid can write instructions in the margin — the
injection corpus tests this). EU residency is a legal requirement, not a preference.

**Revisit if.** On-device / self-hosted EU inference becomes economically sensible for
extraction volume.

### ADR-003 — Job processing: Postgres-backed queue, single worker

**Decision.** `procrastinate` (Postgres-backed) with one worker process. Jobs: photo
extraction, weekly digest rendering, notifications, photo retention
sweep (the generation, dispute-triage and reflection jobs are deferred). All jobs
are idempotent on a natural key (photo hash, mission id, digest week,
retention date). If deferred jobs are enabled, use their natural keys too.

**Rationale.** No Redis, no Celery, one moving part — matches the scale of a pilot, and
the job lifecycle (queued -> running -> retry -> done/failed, crash-recovery, idempotency
under re-delivery) is exactly what the ArtifactPipeline TLA+ spec models.

**Revisit if.** Worker latency blocks UX (then add workers — the spec already covers
concurrent workers) or volume outgrows Postgres queueing.

### ADR-004 — Scheduling: FSRS on topic mastery

**Decision (updated by [DEC-031](17-worksheet-practice.md)).** FSRS per child,
topic and operation, separating exact division from division with remainder. Rating
mapping: failed-after-reveal = Again; correct-after-retry = Hard; correct-first-try =
Good. Aggregate resolved attempts into one daily rating, taking the hardest
outcome. The FSRS adapter replays these Berlin calendar dates with explicit
timestamps, no fuzzing or intraday steps and the locked library defaults.
The pure planner receives due skills in due-date order.

**Rationale.** Spaced repetition is a solved, boring, testable problem; the LLM never
schedules (vision doc, principle 3). FSRS is modern and well-tested; SM-2 is the fallback
if FSRS parameter stability proves problematic.

**Revisit if.** Operation-level review misses specific difficulties.

### ADR-005 — TLA+ scope: two core specs, honestly framed

**Decision.** `specs/ArtifactPipeline.tla` (ingestion state machine: upload -> extract ->
confirm -> gaps -> schedule, with retries and idempotency; invariants: no
photo-derived exercise without confirmed artifact, no duplicate grants from
re-ingested photos; the application also gates the first mission on a
parent-confirmed photograph) and
`specs/EconomyLedger.tla` (earn/spend/refund with idempotency
keys; invariants: balance >= 0, `cumulative_spend <= cumulative_earn` where
`cumulative_earn` includes the initial grant recorded as an earn-type entry, hard
daily earn caps, each cause grants exactly once, grant amounts bounded by the active
validated RewardPolicy, dispute compensation capped at the current balance — never
negative, never retroactively invalidating spends). TLC runs in
CI on bounded models.

**Rationale.** Declared motivation, in order: (1) bounded genuine need — the ingestion
pipeline has real retry/crash-recovery semantics worth model-checking; (2) a deliberate
learning exercise on small, real specs. We do not pretend the whole app needs formal
methods: the deterministic core is largely pure functions covered by Hypothesis, which
mirrors the same invariants. Lean is explicitly out of scope — there is no novel
algorithm to prove; SymPy carries the math trust.

**Revisit if.** A hand-written algorithm with proof obligations appears (e.g. a custom
scheduler), or concurrent workers introduce interleavings PBT misses.

### ADR-006 — i18n: keyed from day one, `de` default, `en` complete

**Decision.** All UI strings through i18n keys (i18next, ICU messages), German default,
English complete (CI checks key parity), locale on the profile. **Math content uses
fixed German conventions regardless of UI locale** in v1: decimal comma, `.` thousands
separator, German unit names — the kid is in a German school; a locale switch must never
re-render exercises in different notation mid-stream. Notation is a property of the
taxonomy/exercise data, not of the UI locale.

**Rationale.** Internationalizable by construction (the user requirement) without
introducing a silent correctness hazard: parsing "1,5" as fifteen or one-and-a-half
depending on locale is a grading bug class, banned by design.

**Revisit if.** Non-German markets become real (then a locale-aware math-notation
migration, Tier 3 by definition).

### ADR-007 — Auth: parent JWT, kid PIN

**Decision.** Parent: email + password, JWT access tokens (short-lived) + refresh. Kid:
profile selection + 4-digit PIN, rate-limited with exponential lockout, per-kid session
token scoped to kid-facing endpoints only. Shared-tablet ergonomics; no kid credentials
to forget.

**Rationale.** Matches the two personas; kid tokens cannot reach parent endpoints
(enforced by router dependencies + PBT family/kid isolation property).

### ADR-008 — Cost-aware LLM architecture (cheap by construction)

**Decision.** Six rules, adopted from the cost analysis (2026-12-13):

1. **No LLM ever grades.** Verdicts are computed in-process (SymPy / `Fraction` /
   integer cents) — the trust architecture and the cost architecture are the same
   decision. Hints and step-by-step reveals render from the *verified structured
   solution plan*, not from model prose.
2. **Client-side image preprocessing.** Resize to the bake-off-decided resolution
   (tiers 1024/1536/2048 px longest edge; default 1536 until measured — 1024 px is
   ~87 DPI on A4, marginal for a 9-year-old's handwriting and teacher marks), WebP,
   deterministic grayscale/contrast pass (a pure function of the input bytes, so
   dedupe hashes are stable). Cuts vision token usage 50–75% and shrinks what leaves
   the device (privacy bonus). Strip EXIF on-device before upload; the server
   also strips it authoritatively. Dedupe hashes the received (preprocessed)
   bytes. These automatic format/size steps are not parent crop/mask controls.
3. **Batch drafting (post-pilot).** If enabled, one `exercise_drafter` call returns
   5–8 exercise drafts with solution plans in a single JSON response. Verification stays per-exercise and
   in-process (verifier cost is zero), so batching amortizes call overhead without
   weakening trust.
4. **Model tiering.** Extraction on the cheapest tier that passes the legal filter and
   the bake-off; drafting on a budget text tier. Planning and scheduling are
   deterministic — there is no LLM in the loop to save on. The first pilot
   uses extraction only; drill drafting, reflection and digest prose are deferred.
5. **Prompt caching.** Stable system-prompt prefix (curriculum rules, JSON schema,
   pedagogical instructions) so providers bill the prefix at cache discounts.
6. **Instrumentation.** Every call logs model tier, token counts, cache-hit flag,
   latency, and retry count. Monthly cost-per-active-kid report; budget alert.

**Post-pilot cost scenario.** ~20 extraction calls + ~10 batched generation calls per kid
per month at budget tiers with preprocessed images = EUR 0.02–0.06 raw; **planning
range EUR 0.05–0.30 per active kid per month** after the legal filter. The earlier
EUR 1–5 figure
stands as the documented premium-tier worst-case ceiling (fallback if the budget tier
fails the bake-off). Pilot scale (<= 6 kids) is negligible; 1,000 kids is EUR 50–300/month.

**Constraint order — cost is third, not first.** (1) Legal: verified EU-region
inference with identifiers removed before transfer — ZDR alone does not qualify; the
cheapest endpoints may fail this, and a children's app does not follow the cheapest
endpoint. (2) Quality: independently labeled full-document extraction quality measured
at the *post-preprocess* pipeline resolution — the bake-off runs on actual pipeline
output, never full-res photos, and treats resolution as a variable, so cost
optimization cannot silently eat the trust KPI. (3) Cost: cheapest provider passing
(1) and (2).

**Deferred (v1.x, explicitly):** client-side OCR pre-pass (Tesseract.js / OS Live Text)
routing printed sheets to text-only models with vision fallback on handwriting or
diagram detection. The provider-port design keeps it additive; it is not pilot-blocking
at cent-level costs. Fuzzy text matching (normalized Levenshtein, LLM only for
wrong-answer hints) is parked for the Deutsch v2 suite.

### ADR-009 — Flexible, bounded reward policy (replaces the effort-only economy)

**Decision.** Coins are earned from effort, verified performance, and revisits; weights
adapt per kid. Mechanism: a versioned `RewardPolicy` — per-event weights (first-try
correct, retry correct, mission complete, streak, warm-up/revisit completion, test
milestone, improvement delta) plus multipliers for weak/overdue mastery bands — is the
only determinant of grant amounts. The `reward_tuner` LLM port *proposes* policy
adjustments (e.g., boost revisit rewards for a kid who skips warm-ups); a proposal
becomes a policy version only after passing the deterministic bounds validator
(min/max per event type, daily earn cap, no negative amounts, max adjustment delta per
version); the ledger executes validated versions. LLM output never reaches the ledger
unvalidated (AGENTS.md rule 1 unchanged).

**MVP scope (planning review, 2026-12-13).** v1 ships the default policy and the
bounds validator — earning, ledger, treasury, reward moments. The `reward_tuner` LLM
port and coin spending (DecorationShop, KingdomEditor) are deferred to post-pilot;
spending surfaces ship as feature-flagged stubs. Coin pacing and catalog pricing
tiers (a moderately engaged kid earns a meaningful purchase every 1–2 weeks) are
designed at unstubbing time. The economy design above is the target architecture,
unchanged.

**Rationale.** Product decision (2026-12-13, planning review): incentives must flex
with what each kid needs to practice — effort-only rewards under-incentivize the
highest-value behavior (revisiting rusty topics) and give weak feedback on verified
performance. Grade-linked earning is admitted in shaped form: parent-confirmed test
outcomes and *improvement deltas* — a kid climbing from a weak base earns more than a
kid already at the top — which inverts the status-harm risk: struggling kids have the
most earning headroom.

**Guardrails.** Hard daily earn caps; verified outcomes only (verifier-checked
exercises, parent-confirmed tests); disputes never earn; policy versions are
event-sourced and reviewable by the maintainer (`knowdom policies` CLI); PBT-019
asserts every reachable policy keeps all grants within bounds; TLA+ ledger spec
includes the policy bound (ADR-005).

**Revisit if.** Anomaly review or pilot feedback shows the caps are wrong — then tune
the bounds, never remove the validator.

## Monorepo layout

```
knowledom/
├── AGENTS.md                    # agent law (read first)
├── README.md
├── docs/                        # product, architecture and verification
├── backend/
│   ├── pyproject.toml           # uv-managed
│   ├── corpus/                  # injection + dispute + golden-sample DATA
│   │                            # (tests are co-located with modules; corpora are data)
│   └── app/
│       ├── api/                 # FastAPI routers (thin)
│       ├── core/                # config, security, clock, ids
│       ├── db/                  # engine, session, migrations env
│       ├── models/              # SQLAlchemy models
│       ├── schemas/             # Pydantic: API DTOs + LLM boundary contracts
│       ├── services/
│       │   ├── ingest/          # F-001/F-002/F-026 pipeline
│       │   ├── generation/      # F-020 hybrid generation
│       │   ├── verification/    # F-021 SymPy trust anchor (keys derived only here)
│       │   ├── grading/         # F-013/F-014 verdicts
│       │   ├── scheduling/      # F-022/F-023 mission assembly + FSRS
│       │   ├── economy/         # F-024/F-030 ledger + policy
│       │   ├── insights/        # F-031/F-032 reflection + weekly digest
│       │   ├── llm/             # F-027 THE ONLY model boundary
│       │   └── disputes/        # F-028 pipeline; F-006 later
│       ├── taxonomy/            # F-025 versioned data + loader
│       └── worker.py            # procrastinate entrypoint
├── frontend/
│   ├── src/
│   │   ├── app/                 # routes, providers
│   │   ├── features/            # one folder per F-ID (feature-map names)
│   │   ├── api/                 # typed, zod-validated client
│   │   ├── i18n/                # F-029 de/en resources
│   │   └── shared/              # ui kit, form module, state
│   └── e2e/                     # Playwright golden flows (unit tests co-located)
├── specs/                       # TLA+ specs + TLC configs
└── tools/                       # knowdom CLI (check, ingest, e2e, record, tlc, ...)
```

## Module boundary contracts

Backend import-linter (CI-enforced; violations are build failures):

| Layer | May import | Must never import |
| --- | --- | --- |
| `api` | services, schemas, core | models directly, llm |
| `services` | schemas, core, llm port, db repositories | models outside repositories |
| `core` (pure: scheduling math, economy rules, grading checks, selection) | stdlib only | api, services, db, llm, models |
| `services/llm` | schemas, core (no DB access) | db, models, api, other services |
| `services/grading` | core, schemas | llm (verdicts are never model output) |
| `db` repositories | models, schemas | api, services |
| `taxonomy` | core | services |

Frontend ESLint boundaries: `app -> features -> {api, shared}`, `shared -> nothing
upward`, `api -> shared`, **no cross-feature imports**, no direct `fetch` outside
`src/api` (instructive message points to the client), no `useEffect` in feature
components (instructive message: "Move data loading into the query loader, side effects
into the XState machine or an event handler — see docs/05, banned patterns").

## Data model (entities)

| Entity | Purpose / key fields |
| --- | --- |
| `Family` | tenant root |
| `Parent` | email, password hash, locale |
| `Kid` | family FK, display name (kingdom name; parent-approved: suggest-from-list + blocklist + length cap), avatar, PIN hash, grade |
| `ConsentRecord` | kid FK, version, granted_at, method (F-005) |
| `Document` | family FK, grouped PhotoArtifacts (multi-page test); one review session per document |
| `PhotoArtifact` | family FK, content hash (dedupe), status, EXIF-stripped, retention deadline (F-026) |
| `ExtractionDraft` | artifact FK, provider, raw (bounded, PII-scrubbed) — never shown to kids |
| `ExtractionItem` | draft FK, problem text, kid answer, teacher mark, partial-credit flag, proposed topic IDs (closed set) |
| `ConfirmedArtifact` | parent-reviewed items -> gap computation input |
| `TaxonomyVersion` / `Topic` / `TopicEdge` | F-025: versioned ontology + prerequisite DAG |
| `GapRecord` | kid FK, topic FK, source artifact FK, severity (recency-weighted failure count), opened/closed (closes at FSRS stability threshold) |
| `Exercise` | topic FK, type (mcq/numeric/fraction/quantity), payload, acceptance spec (equality mode, unit set, formatting tolerance), answer key (verifier-derived only), difficulty band, verifier trace, provenance (template/llm), verification status |
| `ExerciseAttempt` | exercise FK, kid FK, answer (single response or complete ordered-field record), verdict, phase (first/retry/reveal), latency |
| `MissionSession` / `MissionExercise` | F-012: assembled mission (lazily, immutable once started), per-exercise outcome, FSRS rating emitted |
| `MasteryState` | kid FK, topic FK, FSRS state (confirmed-correct school items boost stability, capped at one step per artifact), last review |
| `LedgerEntry` | kid FK, type (earn/spend/refund), idempotency key, amount, active policy version ref, cause ref (attempt/mission/decoration/confirmed artifact) |
| `RewardPolicy` | kid FK (nullable = default policy), version, weights per event type, topic-band multipliers, bounds provenance, proposed_by (llm/maintainer), validated flag (F-030) |
| `ParentSignal` | kid FK, signal type, threshold snapshot, suggested action key, status (new/acknowledged), digest grouping (F-007) |
| `ReflectionProposal` | kid FK, version, proposed topic IDs + rationale + priority + block sizes, validation result, consumed_by mission (F-031) |
| `WeeklyDigest` | kid FK, week, structured snapshot (audit trail), narrative, locale (F-032) |
| `Decoration` / `KingdomItem` | catalog (price) / placed items (validated layout) |
| `ShareCardRender` | deferred with F-018 (v2) |
| `VerdictDispute` | attempt FK, reason enum, status, re-adjudication result, triage classification, resolved_by (re_adjudicator/maintainer), corpus entry ref (F-028) |

## Pipelines

### Ingestion (F-001, F-002, F-026)

Onboarding's first task is a schoolwork photo. M1 asks the parent to frame the
sheet without visible identifiers, preview the whole page and retake an
unsuitable shot; there is no crop/mask editor or problem-entry fallback. M2
adds optional crop/mask editing entirely on-device before upload. If the
parent cannot produce an identifier-free, legible photo, no upload or first
mission occurs. The kid may sign in and see a waiting state until the parent
confirms a photographed result (DEC-005, superseded in part by DEC-006).

`photo -> local preview of original (never uploaded) -> optional on-device
crop/mask (M2 only) -> on-device EXIF strip and deterministic preprocess
(resize to the bake-off-decided resolution, WebP, pure-function contrast pass;
hashes of processed bytes are stable) -> parent previews the **exact final
upload image** and confirms no visible names, class, teacher or other
identifiers, and that every relevant problem and mark in the original remains
legible (otherwise retake or adjust the crop before upload) -> upload only
approved processed bytes -> server EXIF strip + content hash
(on received bytes) -> dedupe check ->
store (absolute upload-time retention deadline) ->
extraction job -> EU-region vision LLM (closed-set topic IDs; prompt also forbids
transcribing personal names) -> Pydantic validation + repair-retry (<= 2) ->
deterministic PII-pattern scrubber over the raw draft before persistence -> parent
review UI (grouped by proposed verdict; lightweight corrections to extracted
fields, retake a new photo or discard for failed, incomplete or uncertain
extraction; never type missing problems) -> confirm -> gap computation
(deterministic: confirmed failures ->
topics; partial-credit items -> gaps at reduced severity; prereq analysis over DAG)
-> next mission plan -> photo bytes and raw drafts deleted within 24h (retention job,
tested)`.

The family and received-byte hash identify a duplicate while an artifact is
not discarded, including confirmed artifacts after payload cleanup. Once
parent discard or the expiry sweep commits, a fresh approved submission can
reuse the exact bytes with a new document, photo, extraction job and
upload-time retention deadline. The old attempt stays discarded, and replaying
any old request key returns the original result. Extraction jobs are scoped
to their original photo; only bounded automatic worker/schema retries reuse
an artifact and its deadline. Confirmation and practice reference the new
document, not the discarded attempt.

Discard unreviewed drafts one hour after upload and notify the parent. Delete
duplicate bytes immediately and purge discarded bytes and raw drafts within 24
hours. Regardless of extraction or review state, photo bytes expire no later
than the one-hour upload deadline; enforce expiry on access and in the retention
sweep so a stalled worker cannot extend it. Cancel/ignore jobs on family erasure:
a worker must re-check family existence and artifact status before committing
results, and an erased family's late output cannot recreate rows or objects.
Never upload a photo with visible identifiers. Store and send only the
parent-reviewed identifier-free version; M1 achieves this by framing/retaking,
M2 can also crop/mask locally. The app does not claim automatic PII detection.
Prompt-level "do not transcribe names" and post-extraction scrubbing are
defense in depth, not pre-upload redaction. Temporary photo storage is
permitted only within the F-026 retention window, never as an archive.
The comparison/attestation is a parent safety gate, not automatic detection
of omitted work; separately labeled whole-document evaluation remains the
pilot quality gate. A crop that removes a relevant item must be rejected
before upload, even if the remaining extracted items are individually valid.

Multi-page tests upload as a `Document` group (one review session per document).
Homework has no teacher marks: the system computes correctness (transcribed answer
vs. the verifier-derived key) and the parent confirms — the parent gate catches
transcription errors, which would otherwise become wrong correctness attributions.

Extraction quality tiers: Klassenarbeit (teacher marks = ground truth, high trust),
homework (medium), class work (noise-prone; parent confirmation always gates).

**Usable draft and receipt.** One-action confirmation is available only when
every detected item has a legible problem and answer, an unambiguous correctness
assessment (teacher mark where applicable, computed answer for homework), and
closed-set topic mapping; the parent sees the complete item count and proposed
topics before confirming. Missing pages/items, uncertain marks/answers, unmapped
topics, or a failed extraction block one-action confirmation: show the uncertainty,
allow corrections to existing extracted fields, retake a new photo or discard; never
require typing missing problems and never silently count absent items
as correct. Confirmation records a small receipt with document ID, confirmed
item count, topic IDs/names and the date the page becomes eligible. Newly
confirmed work can inform the next unstarted mission, including that day,
without changing active work. The receipt and later parent-visible practice
result link back to the same confirmed document.

**Extraction evaluation.** Use independently labeled *complete documents*, not
accepted-unchanged as a proxy for accuracy. By artifact tier and pipeline
resolution report detected and omitted items (including missing pages), wrong
answer transcriptions, incorrect teacher marks and topic mappings, abstentions,
retake share and item count, and median active review time including
correction. Keep denominators (labeled documents/items, reviewed items, marked
items) and uncertainty intervals visible; do not score abstentions as correct.
Count uploads per eligible schoolwork opportunity as well as uploads per week;
record the opportunity and whether it was captured, not just successful uploads.

### Exercise generation (F-020, F-021) — the trust pipeline

The [opt-in local AI-teacher trial](19-ai-teacher.md) exercises keyless
numeric model drafts with synthetic data. The pilot and release gates below
still apply.

Two sources, one verifier, no exceptions:

1. **Templates.** Parameterized drill generators per topic (seeded RNG, Zahlenraum
   constraints and difficulty bands from the taxonomy — see docs/07). Generators emit
   **operands and structure only — the draft schema has no key field**, so the answer
   key is always derived by the independent SymPy verifier path (uncorrelated with
   generation; golden human-reviewed samples per template anchor ground truth).
   Deterministic, infinite volume, cannot hallucinate. The default source for drills
   and, in v1, for word problems (below).
2. **LLM drafts (post-pilot).** If enabled later, drafted in **batches of 5–8 per call** (ADR-008).
   Drafts carry a *structured solution plan* (typed steps with expressions); the
   verifier evaluates the plan with exact arithmetic; the answer key is the *computed*
   result; the model's claimed answer must match it; Zahlenraum and unit constraints
   are re-checked; MCQ well-formedness (exactly one correct; distractors drawn from
   near-miss classes defined per topic in the taxonomy) is enforced — per exercise,
   in-process, at zero marginal cost. **Word problems (Textaufgaben) in the pilot are
   verified slot-templates**: the template owns the problem-to-plan mapping and
   fills scenario slots from fixed validated sets. Later LLM slot filling can
   supply names/objects/quantities in validated ranges; SymPy cannot verify that
   prose matches a plan, so the mapping is structural, not checked.
   Free-drafted word problems with a cross-model semantic
   check are a v1.x extension; the boundary is stated honestly in docs/01.

**Acceptance policy (grading semantics).** Every exercise carries an `acceptance` spec
generated with the key: equality mode (`exact_form` | `value_equivalent` |
`canonical_form_required`), allowed unit set, formatting tolerance (leading zeros,
thousands separators). The runtime checker and dispute re-adjudicator use the
same frozen exercise, key, and acceptance spec. A suspected wording or policy
defect goes to the maintainer; symbolic value equivalence alone does not override
`canonical_form_required`. Per-topic defaults live in the taxonomy (docs/07).

**Readability is part of validity.** Deterministic gates run at the verifier boundary:
sentence-length bound, grade-4 vocabulary list, fixed character-name set; plus a
weekly five-item human audit sample during the pilot.

Failed verification -> regeneration (<= 2) -> template fallback when LLM drafting
is enabled; the first pilot uses verified templates only. Every exercise row
stores the verifier trace (what was checked, with what result). Rejection rate is a
KPI (target below 20% for generated drafts): persistent high rejection means the prompt or difficulty band is wrong,
never that the verifier should loosen.

### Mission assembly (F-012, F-022, F-023, F-031)

The kingdom shows both mission cards and explains how to unlock unavailable
choices. No mission starts before a parent confirms schoolwork. With an
unfinished mission, Resume takes priority and both starts are disabled.

Each [recipe](17-worksheet-practice.md) produces exactly 12 distinct verified
exercises in at most one block per topic:

- Fresh covers each of the oldest eight unpractised confirmed pages, leaving
  overflow for later Fresh missions. Target five mistakes and three correct
  examples from those pages, two mistakes from used pages and two due reviews.
- Reinforcement draws only from previously practised pages, targeting six
  mistakes, two correct examples and four due reviews.

Draw warm-ups only from due topics, oldest due first. Fill shortages from
eligible worksheets, favouring mistakes. The same source limits apply to
review substitutes. A single correct item on the only confirmed page can
supply all 12 variants (DEC-008). Each exercise has its own identity, key
and attempt record.

The plan is deterministic for the child, Berlin date, sequence and its inputs.
After completion, the child can start another bounded mission from confirmed
history, without a new upload. Concurrent starts share the active mission.
Reusing a start key returns its original mission even after completion.
Postgres enforces unique sequences per child and date and at most one active
mission per child. A retried submission returns the persisted verdict for
(mission ID, exercise ID, phase), not another attempt or grant. Ledger grants
apply the shared Berlin completion-day cap atomically; the cap does not stop practice.

The plan is assembled on start and **immutable once started**. A page confirmed
mid-mission joins the Fresh queue, even that day. Both daily and
extra missions resume across Berlin midnight under their original identities.
DEC-044 bases rewards on the actual source pages; DEC-045 gives ambiguous
legacy candidate links new-page priority until first proven use.
Persist attempts on submission. Only sequence 1 updates FSRS, at most once per
skill on its original mission date. Extra attempts remain in history without
changing stability or due dates; count distinct practice days separately
from default and extra mission completions.

**Future planning only:** prerequisite drills, reflection recaps, ranking gaps
by recency-weighted failure count and overdueness, stability thresholds for
closing gaps, and difficulty ramps are not current fallback sources.
The proposed gap policy would close a gap after crossing a versioned stability
threshold with two Good ratings at least N days apart. A proposed schoolwork
stability boost for correct items would be capped at one step per artifact.

### Practice reflection (F-031)

The [local synthetic trial](19-ai-teacher.md) exercises evidence-backed
reflection within the selected Fresh or Reinforcement recipe. Pilot practice
continues to use the deterministic recipes.

Deferred from the first pilot by DEC-003. The pilot uses the worksheet
recipes above. The following contract applies only if reflection and
prerequisite planning are introduced:

An async job (after each artifact confirmation, after a completed mission, and weekly) asks the
`practice_reflector` LLM port to reflect on the kid's attempt history, mastery
trends, and the prerequisite DAG, and to propose the next practice plan as structured
data: topic IDs (closed set of the active taxonomy version), per-topic rationale,
priority, and suggested block sizes. The proposal is validated deterministically —
topics exist, are DAG-relevant to the kid's weak/overdue set, workload caps hold —
and stored as a versioned `ReflectionProposal`. Validation is all-or-nothing per
proposal: a partially valid proposal is rejected, never partially applied. Mission
assembly consumes at most the latest validated proposal that matches the current taxonomy and still passes the relevance and workload checks; with no valid proposal the
deterministic FSRS+DAG plan runs unchanged. The deterministic prerequisite walk
(F-023) remains the floor; reflection reaches further back when the history justifies
it (e.g., place-value errors behind chronic multiplication slips).

### Grading & verdict (F-013, F-014)

For [staged numeric exercises](15-staged-answers.md), freeze the layout,
per-field acceptance rules and composite key on `Exercise`. The verifier
checks the decomposition and derives every key before publication.
Navigation never submits an attempt. Grade the complete record together;
all fields must pass. Freeze that record and all field rules for disputes.
Only exercise resolution feeds scheduling and rewards.

Answer -> deterministic check (exact rational / unit-aware compare / MCQ index) ->
verdict. Incorrect: one retry with hint derived from the solution plan; then reveal with
step-by-step explanation. Attempt recorded with phase; FSRS rating emitted; economy
grant computed from the active validated RewardPolicy (never by the model, never by
the client).

### Parent signals and weekly digest (F-007, F-032)

Parent signals suggest concrete actions when something is off: mission
completion dropping, a topic not improving despite repeated practice (prerequisite
gap?), retry/frustration spikes, rising dispute rate. Signals are computed from
existing structured data by deterministic, versioned thresholds — no model in the
loop — and rendered through i18n templates in both locales.

The [F-003 dashboard](18-parent-dashboard.md) gives parents advice based on
verified practice records. Its summaries never drive scheduling or alerts.

The weekly digest (F-032) is an async job that assembles a structured snapshot of the
week (mastery deltas, default and extra missions completed separately, distinct
practice days, points earned, weak topics, open signals, deterministic
recommendations). In the first pilot, both figures and locale-complete connecting
text render from deterministic templates; no reflection proposal or LLM digest
prose is required. The snapshot is stored as the audit trail. Later LLM connective
prose, if approved, must contain no numbers, links, or markup.

### Notifications (F-033)

The loop's delivery channel: a parent channel via web push when the PWA is installed
(iOS requires home-screen install, 16.4+ — install guidance is part of F-005
onboarding) with email fallback; a weekly "any new schoolwork?" nudge when no artifact
arrived; a kid channel via an after-school reminder at a parent-controlled time. All
notifications are i18n-templated, scheduled by the worker (ADR-003), and opt-out per
channel. An unprompted app loses to kitchen-table friction — the adherence KPI needs
a trigger.

### Dispute pipeline (F-014 report button, F-028; F-006 later)

For M1, the report is exercise feedback. The app records the reason with the
frozen attempt, once per attempt, and the existing `knowdom disputes` command
lists the feedback. The resolution design below is deferred by
[DEC-027](09-decision-log.md#dec-027--collect-exercise-feedback-without-resolving-reports-in-m1).

Parents never triage disputes (the parent is the bottleneck; the parent's minute is
spent photographing). The pipeline:

1. `Report Verdict` (kid, with reason picker; rate-limited) -> `VerdictDispute(open)`
   with frozen context (exercise payload, answer key, verifier trace, attempt).
2. **Deterministic re-adjudication** (immediate, in-process): replay the frozen
   exercise payload, verified key, acceptance mode, allowed units, formatting
   tolerance, and submitted answer. Auto-overturn only if that original rule
   accepts the answer and the recorded verdict rejected it; then remediate
   (attempt, mastery/FSRS, ledger compensation), queue the kid-facing correction,
   and add a passing regression before closure. For `value_equivalent`, `0,5`
   and `1/2` may agree; for a simplest-form exercise with
   `canonical_form_required`, `2/4` does not become correct merely because its
   value equals `1/2`.
3. **Maintainer review** (unresolved or suspected wording/acceptance-policy defect,
   batched via the `knowdom disputes` CLI): the only actor besides
   re-adjudication that can overturn. LLM close-vs-escalate classification
   (F-006) is deferred; the MVP never automatically closes an unresolved case.

All closed disputes append to the dispute corpus (docs/05): overturned -> blocking
regression test; upheld -> stability case. Escapes drive the escape-rate KPI
([pilot safeguards](verification/pilot.md)).

### Economy (F-024, F-030) and kingdom (F-016..F-018)

Grants come from the active `RewardPolicy` (F-030, ADR-009): effort events (first-try
correct, retry correct, mission complete, weekly streak milestone on scheduled school
days), revisit events (warm-up completion, bonus multiplier for overdue or
low-mastery topics — steering practice where it is needed), and verified performance
events (parent-confirmed test milestones, mastery improvement deltas; improvement
earns more than level). Every grant is computed deterministically from (event,
active policy version) with an idempotency key per (cause, id); hard daily earn caps
are enforced at the ledger. Dispute compensation is capped at the current balance:
debt is forgiven, balances never go negative, and past spends are never
retroactively invalidated (encoded in the TLA+ spec, ADR-005). Spends (stubbed in
v1, ADR-009): decoration catalog, server-validated layout. The MVP home shows
the treasury and basic progress stats, without a visual kingdom; presentation
and share-card rendering return after the MVP (F-018, Later).

## API surface sketch

`/auth/*` (incl. password reset), `/account/recovery` (F-008), `/data/export` and
`/data/delete` (F-009), `/notifications/*` (F-033 preferences), `/kids/*`,
`/artifacts` (upload, list), `/artifacts/{id}/review` (confirm),
`/gaps/summary`, `/missions/today`, `/missions/{id}/exercises/{n}` (submit attempt),
`/signals` (list, acknowledge), `/digest/current` (F-032), `/disputes` (kid: create;
read-only list for the parent; resolution is maintainer-only via the `knowdom
disputes` CLI), `/kingdom` (get; layout stubbed in v1), `/shop/catalog` (read-only;
`/shop/purchase` stubbed off in v1), `/ledger`,
`/taxonomy/active`. The infrastructure probes are unauthenticated: `/health`
reports API liveness; `/ready` returns 503 when Postgres is unreachable or
the expected database migrations and queue tables are unavailable.

Kid-scoped token reaches only: missions, attempts, disputes (create), kingdom, shop,
sharecard. Other protected routes require the parent token (router dependency + PBT
property PBT-010 isolation).

## Frontend architecture

Vite + React + TS. Server state: TanStack Query over the typed API client (zod-validated
responses; client generated from OpenAPI, drift is a CI failure). Session runner: XState
machine mirroring docs/04 (PBT asserts reachable states within the chart). i18n:
i18next with `de`/`en` resources, key-parity CI check. Feature folders per F-ID; tests
co-located; file size limits per AGENTS.md.

## Runtime and deployment

**Local synthetic proof of concept (PoC): $0 fixed hosting cost.** DEC-010 and
DEC-019 keep M1 runnable locally with temporary PostgreSQL tables. The hosted
pilot design below applies separately. An EU region alone does not establish
EU-only processing.

### Cheapest PoC options (synthetic data only)

| Setup | Fixed hosting cost | What it demonstrates / limitation |
| --- | --- | --- |
| Local Postgres + API + worker + frontend, fake-LLM fixture and local mail sink | $0 fixed hosting cost | Full synthetic-data demo and verification without cloud deployment; only reachable from the developer machine unless explicitly shared. |
| Free Render Frankfurt web service + free static site; free Supabase Postgres in the **specific Frankfurt region** | $0 within free quotas | Shareable synthetic-data demo. Render sleeps after 15 minutes idle (roughly one-minute restart); Supabase pauses after one week idle, has 500 MB database space and **no automatic backups**. Render has no free always-on background worker. Run job processing only during active demo requests or locally; do not claim retention jobs, reminders or worker reliability are verified by this topology. Never store PoC state or photos on Render's ephemeral filesystem. |
| Oracle Cloud Always Free VM in an EU home region, with Postgres, API, worker and frontend on one VM | $0 if an eligible VM is available and all usage stays within free quotas | Potentially a complete always-on **synthetic-data** PoC; higher setup/security/backup burden, limited capacity and no SLA. Check EU home-region and VM availability before committing; do not treat an unprovisioned free VM as guaranteed. |

Render's free Postgres is another $0 option for a short demonstration, but expires
after 30 days and has no backups. Render's free web-service quota is shared across
the workspace (750 instance-hours/month); bandwidth/build limits and external
traffic restrictions also apply. Keep synthetic fixtures, no real child/family
data, and no real worksheet photos on the free-hosted PoC. Static SPA assets may
use a global CDN only if they contain no family or child data.

**Static site ≠ static product.** Vite builds the React frontend to static files,
which can call the live FastAPI service; the API still needs Postgres, job
processing, private photo handling and scheduled retention. A static-site-only
deployment cannot implement the schoolwork-to-practice loop.

### Hosted pilot (F-001/F-026)

[DEC-024](09-decision-log.md#dec-024--keep-pilot-worksheets-outside-ovhcloud-system-backups)
selects **OVHcloud VPS-1 in Germany** (2 vCores, 4 GB RAM, 40 GB NVMe).
Run the frontend, FastAPI, Postgres and worker behind HTTPS on one host with
Docker Compose. The operator owns patching, monitoring and recovery from loss
of this single server.

The [daily OVHcloud backup](https://www.ovhcloud.com/de/vps/vps-backup/)
copies the system disk. [PostgreSQL table exclusions](https://www.postgresql.org/docs/current/app-pgdump.html)
only filter logical exports. Database files and transaction logs can still
contain deleted bytes. Use two private Scaleway Paris buckets with separate
access and retention rules:

- **Temporary content:** Stream approved photos and raw extraction drafts to
  encrypted, non-versioned storage. Keep only opaque references and lifecycle
  metadata in Postgres and jobs until confirmation. Keep payloads out of proxy
  buffers on disk, temporary files, swap and logs. Under [DEC-020](09-decision-log.md#dec-020--one-hour-worksheet-review-window-and-local-expiry-notices),
  block reads and commits one hour after upload, even on retry. Purge both
  payloads at that deadline or an earlier scheduled terminal purge. Enforce
  expiry in the app independently of bucket cleanup.
- **Recovery:** Encrypt filtered logical exports of durable data before upload.
  Keep temporary payloads out of exports. Before reopening a restored service,
  reconcile deletions and expired references, including queued jobs. Never
  restore an erased family or restart extraction for a missing object.

Object writes cannot commit in the same transaction as the job. Test interrupted
uploads, orphan cleanup after database rollback, duplicate delivery, and late
worker writes after erasure. With synthetic markers, verify both a mounted VPS
backup and a restored export contain neither photo nor raw draft content.

**Planning estimate (2026-12-14):** [VPS-1](https://www.ovhcloud.com/de/vps/vps-deutschland/)
from €4.53 plus [Scaleway Standard Multi-AZ](https://www.scaleway.com/en/pricing/storage/)
at €0.01606/GB-month before VAT for 1 GB temporary and 10 GB backup storage:
**about €4.74/month including German VAT**. Excludes traffic, domain, email,
inference and operator time. The [additional disk](https://www.ovhcloud.com/de/vps/options/)
alternative starts at €2.56/month extra but preserves single-database writes.

### Vision inference candidates (researched 2026-12-13; M1 selects OpenAI)

If a VPS hosts the app, database and worker, worksheet image understanding
remains a **separate, usage-billed API service**. OVHcloud offers *both* VPS
and inference, but its AI Endpoints product does not run on the VPS or inherit
the VPS backup, location or processing terms. One vendor may simplify billing
and vendor review; each service and its data path still need separate
verification. Prices below are published token rates, not cost per worksheet:
image tokens, output length, retries, tax and currency affect the bill.

| Candidate | Published image-capable route and price | What remains to establish |
| --- | --- | --- |
| [OVHcloud AI Endpoints — Mistral Small 3.2](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/mistral-small-3-2-24b-instruct-2506/) | Image input and JSON schema output; $0.10/M input and $0.31/M output tokens. [OVHcloud says](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/) AI Endpoints are hosted and run in the EU and retain only billing data. | Verify model availability, image request route, contract/DPA, logs and subprocessors; measure handwritten answers, teacher marks and omissions. A same-vendor VPS is not proof of a private connection to inference. |
| [Hetzner Inference API — GLM 5.3 Flash](https://www.hetzner.com/ai/inference-api) | Image input; €0.10/M input and €0.40/M output tokens excluding VAT, no base fee. [Hetzner documents](https://docs.hetzner.com/ai/inference-api/data-protection/) processing on its own servers in Germany/Finland and no stored prompt/response content. | Newer service with a small model catalog; verify account terms and extraction quality. EU location is not selectable between its two sites. |
| [Scaleway Generative APIs — Serverless](https://www.scaleway.com/en/docs/generative-apis/faq/) | Token-billed vision/OCR models hosted in European data centers; model-dependent rates. | Select an actual available vision model, check price, privacy terms and quality. Serverless and hourly-billed dedicated deployments are different products. |
| [Mistral regional inference](https://docs.mistral.ai/inference/regional-inference) | `api.eu.mistral.ai` for supported EU-region models; 10% regional price uplift. | Confirm the exact image model is listed on the EU endpoint and supports the needed request format; regional Files API is unavailable and some control-plane metadata may leave the region. |
| [OpenAI EU API](https://developers.openai.com/api/docs/guides/data-residency) | EU project/endpoint may be available to eligible organizations; subscription credits do not confer eligibility. | Confirm project eligibility, image-model/endpoint EU *processing* support and contractual terms before considering real photos. |

OVHcloud offers more than one [vision-capable model](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/).
For a synthetic-worksheet bake-off, compare Mistral Small 3.2 against
[Qwen3.5 9B](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/qwen-3-5-9b/),
[Qwen3-VL 30B-A3B](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/qwen3-vl-30b-a3b/)
and [Nemotron 3 Omni 30B](https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/nemotron3-omni-30b/).
At the published USD rates, an *illustrative*, not measured, small-photo
request with 2,000 billed input tokens (image plus prompt) and 500 output
tokens costs about $0.00036, $0.00033, $0.00059 and $0.00067 respectively.
The image token count varies with model and resolution: record actual usage,
retries and omissions before estimating cost per usable worksheet.

Azure OpenAI EU Data Zone and Vertex EU remain possible enterprise/regional
alternatives, not presumed equivalent to EU-only processing. Do not select by
model publisher's nationality or an EU-facing URL alone: identify the actual
operator, inference route, retained content, operational metadata and
subprocessors. An open-weight model developed outside the EU can still be
operated entirely in the EU by an EU provider.

**Evaluation path:** DEC-009 selects OpenAI API extraction for M1, subject
to verified EU processing and a synthetic-image live smoke test; the other
candidates are research, not automatic fallbacks. Compare complete synthetic
worksheets at the actual preprocessing resolutions, recording item omissions,
handwriting and mark errors, structured-output failures, latency, retries
and cost per usable draft. Then, only after consent/pre-upload identifier
removal and vendor-processing gates, run an independently labeled bake-off
on consented real worksheets. If the requested OpenAI route cannot clear
the legal filter, block live photo inference and escalate the provider
choice to the owner; do not revert to manual problem entry or silently
switch vendors. Do not infer worksheet cost from text-token rates alone or
treat a cheap VPS as inference capacity.

Eligible paid **ChatGPT Pro 100** subscribers can claim an API grant of **up to
$100 per monthly billing period** for the linked API organization, including
Responses image-understanding usage. The subscription must have been paid for
at least seven days; the first grant is prorated, unused credits expire each
period, and the grant must be activated and visible in API billing. This corrects
the earlier assumption that Pro credits cannot cover API usage. It does **not**
automatically enable EU processing: verify that the linked API organization is
eligible to create an EU-resident project, use that project's key with
`eu.api.openai.com`, and check the chosen model and image-understanding endpoint
support EU *processing*, not just storage. OpenAI says to contact sales for
residency eligibility and that newer eligible models incur a 10% EU uplift.
System data may still be processed outside the region. Use synthetic worksheets
for experiments; for real worksheet extraction DEC-006 requires identifiers
absent before upload. If the EU path is unavailable, disable live image
inference and escalate to the owner; do not require parents to type problems
or silently substitute another provider. Credits do not waive privacy
requirements.

### Later real-data pilot comparison (researched 2026-12-13)

Prices are public list prices, approximate monthly fixed floors in provider billing
currencies, before tax, usage overages, email, model inference, domain, and any
separate storage. The OVHcloud VPS selected above is a lower fixed-cost
alternative to these managed-service combinations; its backup and operator
costs are not included in its base VM price. Confirm pricing and workload size
before provisioning.

| Candidate | Fixed pilot floor | Benefit | Unresolved cost / privacy / operations |
| --- | --- | --- | --- |
| Render Frankfurt API + worker; Supabase Frankfurt Pro Postgres and Storage; Render static site | ~$39/month ($7 + $7 + $25) | Managed database, daily backups, few components | Database crosses vendors over TLS; Supabase Storage uses a global CDN even for private/signed objects, so photo processing/cache geography is **not established**. DPA, logs, backups and subprocessors need review. No direct browser-to-Storage photo access until resolved. |
| Render Frankfurt API + worker + paid Render Postgres; separate EU object storage; static site | ~$20/month ($7 + $7 + $6) **plus database and photo storage** | Private regional network for API/worker/database; paid Postgres has region-local PITR | Small $6 DB has only 256 MB RAM; benchmark queue + app before choosing. Database storage is separately billed (Render lists $0.30/GB/month). Select an EU object store and verify its processing path, backups and deletion. Example: Hetzner EU bucket adds ~€6.49/month before tax; S3 Frankfurt is usage-priced with no storage minimum but more IAM/configuration work. |
| Single-cloud EU-region compute + Postgres + object storage | Quote after workload sizing | Fewer cross-vendor data paths and finer infrastructure controls | More provisioning, IAM, operations and likely higher fixed database cost; EU region alone still does not settle support/subprocessor transfers. |

Pricing sources: [Render compute and Postgres](https://render.com/pricing),
[Render free-instance limits](https://render.com/docs/free),
[Supabase pricing](https://supabase.com/pricing),
[Supabase regions](https://supabase.com/docs/guides/platform/regions),
[Supabase Storage CDN](https://supabase.com/docs/guides/storage/cdn/fundamentals),
[OpenAI Pro API credit benefit](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions),
[OpenAI API data residency](https://developers.openai.com/api/docs/guides/data-residency),
[Oracle Always Free resource limits](https://docs.oracle.com/iaas/Content/FreeTier/resourceref.htm),
[Hetzner EU shared compute](https://www.hetzner.com/cloud/regular-performance/),
[Render Postgres backups](https://render.com/docs/postgresql-backups),
[Hetzner Object Storage](https://www.hetzner.com/storage/object-storage/overview/),
[AWS S3 pricing](https://aws.amazon.com/s3/pricing/).
VPS candidate and operational evidence:
[OVHcloud Germany VPS plans](https://www.ovhcloud.com/de/vps/vps-deutschland/),
[independent VPS hands-on review](https://www.techradar.com/pro/ovhcloud-vps-hosting-review),
[VPSBenchmarks provider trials](https://www.vpsbenchmarks.com/hosters/ovhcloud),
[Docker Compose](https://docs.docker.com/compose/),
[Coolify Compose deployment](https://coolify.io/docs/applications/build-packs/docker-compose).
The static bundle may use a global CDN only if it contains no family or child data;
all authenticated responses must be non-cacheable. No image, extracted text, parent
email, child identifier or token may be placed in static assets, cacheable paths,
logs, traces, public previews, build artifacts, or third-party analytics;
private in-app parent previews remain on-device in the capture flow.

**Decision gates before real pilot data:**

1. Confirm German availability, commitment, renewal and checkout total. Obtain
   owner approval of the budget ceiling before provisioning.
2. Verify each vendor's actual processing route and DPA/subprocessors for the
   photo, derived records, logs, support, backups, email, push, and inference.
   EU primary storage does not prove EU-only processing; obtain legal/privacy
   review before asserting compliance. If the photo route cannot be verified,
   disable real-photo upload; DEC-006 removed the manual-entry fallback.
3. Verify the private EU photo path does not distribute bytes to
   global caches; do not issue browser-accessible signed image URLs before proving
   caching/residency. Use the non-versioned bucket and authorized API-streamed
   previews with `Cache-Control: no-store`, subject to owner approval and a tested
   processing path. Verify deletion including CDN, versions, browser caches and
   provider backups. Prove the one-hour upload deadline and earlier terminal
   purges on the selected platform, including when extraction stalls.
4. Choose an EU-compatible transactional email route for recovery, digest and
   fallback reminders (including DNS/SPF/DKIM, webhook and deletion policy);
   verify push endpoint/subprocessor implications and provide opt-out. A
   provider's marketing claim of EU hosting is not the processing-route proof.
5. Test backup/restore and family erasure together: a restore must not resurrect
   erased families or expired photo bytes. Define the backup retention and
   deletion disclosures with legal review, plus a no-PII observability policy.
6. Exercise real Postgres concurrency, worker restart/idempotency and API/worker
   memory use on the chosen pilot plan; upgrade if tests show it insufficient.
   Only deploy pilot data once these gates and the Phase-4 legal checklist pass.

Secrets via environment; `.env.example` documents every variable; no secrets in
code or CI logs (gitleaks in CI). Local dev uses local Postgres via Docker;
ADR-003's queue needs Postgres and SQLite is only for pure-core unit tests.
Seeded demo family and deterministic fake-LLM fixtures drive E2E and evidence
recordings. M1 must start locally through documented `knowdom` commands with
frontend, API, worker and persistent Postgres (DEC-010); the full synthetic
journey, including restart/re-entry, works without an OpenAI key or external
email account. Configure auth email in local development to an inspectable
local mail sink; token issuance, expiry, one-time consumption, PIN and family
authorization still execute normally. Reject the local mail adapter in
real-family deployments. The live OpenAI adapter's separately verified
EU-route/synthetic-image smoke test is an additional M1 gate, not a local
startup dependency.

## Security notes

PIN lockout (exponential); rate limits on auth and upload endpoints; upload constraints
(type, size); logging redaction (no kid names, no photo bytes references beyond ids);
injection corpus tests at the LLM boundary; gitleaks; dependency audit in CI; Tier 3
classification for auth/migrations/deps.

## Open questions (resolve in Phase 0/1)

1. Verify the configured OpenAI API vision route actually satisfies ADR-002
   EU-region processing before **any** live schoolwork-image inference.
   The initial API choice (DEC-009) is not evidence of residency. Separately,
   after consent and pre-upload PII removal, evaluate extraction on independently
   labeled complete real documents across ADR-008 pipeline resolutions before
   pilot use. If the requested OpenAI route cannot meet the legal filter,
   do not send photos or silently substitute another provider; escalate the
   provider choice to the owner. Use the candidate comparison above to
   inform a future owner decision if replacement becomes necessary; measure
   omissions, handwriting, teacher marks, structured-output failures and
   actual cost per usable draft at pipeline resolution.
2. FSRS implementation (reference Python lib vs vendored) — decide by code quality and
   test coverage, Tier 2.
3. Review the taxonomy against the Brandenburg Lehrplan selected in
   [DEC-013](09-decision-log.md#dec-013--brandenburg-for-mvp-with-future-parent-curriculum-selection).
4. Git hosting workflow details: GitHub Actions + merge queue config, branch protection,
   issue templates (repo currently targets `github.com/nonvisual/knowledom`).
5. Budget approval and EU processing-route proof for every service (above);
   resolve before provisioning pilot infrastructure, not before the local
   synthetic M1 checkpoint (DEC-010).
