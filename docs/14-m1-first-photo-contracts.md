# M1 first-photo contracts and implementation handoff

[Issue #18](https://github.com/nonvisual/knowdom/issues/18) ·
[M1 milestone](https://github.com/nonvisual/knowdom/milestone/1) ·
[M1 exit criteria](12-mvp-vertical-milestones.md#m1--one-photographed-sheet-produces-the-first-targeted-mission)

This is the M1.01 contract, version 1. It defines what the implementation
issues must prove. The synthetic fixture and exact contract revision are
subject to maintainer review before downstream use.

## Fixture and curriculum

The fixture ID is `m1-a4-single-error`. The exact received image is
[worksheet.png](fixtures/m1-a4-single-error/worksheet.png); the SHA-256 is
`1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763`.
The raster has one page, no visible identifiers, and one item: `47 + 28`
in columns, answered `65`, marked incorrect. The deterministic provider's
immutable output is [extraction.v1.json](fixtures/m1-a4-single-error/extraction.v1.json).
It transcribes the observed answer and mark; it does not supply a verdict or
key. The [independent key](fixtures/m1-a4-single-error/key.v1.json) records
`75` with carrying. A separate GPT‑6 Luna read of the raster, without the
fixture payload, confirmed the one item, red cross, absent identifiers and
byte digest, and solved it by carrying. The closed mapping is `DE-BB / taxonomy/v0.1 / A4`
(*Schriftliche Addition*), from the [Brandenburg curriculum crosswalk](13-brandenburg-grade-4-mathematics.md)
and [versioned topic data](../backend/app/taxonomy/data/v0.1/topics.json). `A1`
and `A3` are prerequisite definitions; neither is a practice topic for this
fixture. The M1 consumer in #26 serves this subset of the broader crosswalk.
Any change to the bytes, expected payload, or `A4` definition requires an
explicitly reviewed revision; never update the fake response to hide a regression.

## Scope, IDs and versioning

Use the `/api/v1` namespace for the HTTP contract. Persist `contract_version=1`
on the records below; the provider envelope independently identifies
`vision-extraction.v1`. IDs are opaque and service-issued, with separate
types per record. Symbols in [the examples](fixtures/m1-a4-single-error/examples.v1.json)
stand for opaque IDs. Timestamps are UTC instants; practice dates and daily
reward/FSRS boundaries use `Europe/Berlin`. Numbers used for grading are
exact: M1 operand integers and submitted/expected integers encoded as base-10
strings. No fields are interchangeable across ID or version types.

The authenticated principal establishes `family_id`; family ownership is
enforced on each load and mutation, and links cannot cross it. A kid principal
can access only its own practice, attempts and committed treasury; parents
manage their family's documents and read their linked outcomes. Neither
client nor provider can assign ownership, grading policy, currency or reward.
Worker jobs carry family, photo and draft context from trusted storage and
recheck it at commit. A caller in another family receives the same `404`
as for an absent record.

Persist `curriculum_id` and `taxonomy_version` with every topic-bearing
record, or via its immutable source link. M1 resolves those values from
pilot configuration (`DE-BB`, `taxonomy/v0.1`). A future authenticated parent
setting can select a supported curriculum for the child's new work without
changing the API record shapes or repointing existing photos, receipts or
started missions. Each curriculum can have its own active taxonomy version;
unreviewed topic IDs cannot be substituted across curricula. M1 exposes no
curriculum-selection UI or mutation.

## HTTP and persisted records

Fields marked internal never appear in kid responses. Parent views omit raw
model envelopes, temporary storage references and verifier keys.
The linked examples are record snapshots and selected response bodies, not
an API log. All records belong to the upload's family; a record may inherit
that scope from an immutable source link. The examples abbreviate the other
exercise/attempt bodies and use illustrative reward amounts, not policy defaults.

| Record | V1 fields (in addition to version, typed ID and scope) | States / ownership |
| --- | --- | --- |
| `Photo` | `document_id`, `received_sha256` (internal), `uploaded_at`, `expires_at`, `purge_at` (set at terminal transition), internal sanitized object reference | `uploaded`, `extraction_queued`, `extracting`, `awaiting_retry`, `draft_ready`, `awaiting_parent_review`, `extraction_failed`, `confirmed`, `discarded`. Duplicate rejection is an upload outcome, not a second durable record. Purge clears temporary content independently of status. |
| `Document` | `kid_id`, ordered `photo_ids` (one in M1), pinned curriculum/version, `draft_id?`, `receipt_id?` | `pending`, `awaiting_review`, `confirmed`, `discarded`. One review session per document; on retake discard first, then upload new bytes. |
| `Draft` | `document_id`, `revision`, pinned curriculum/version, typed `coverage`, `issues[]`, `items[]` | `complete` or `incomplete` coverage; `clear` or `uncertain` legibility per item. One stable ordinal per page scope. Item contains page, ordinal, layout, operation, operands, observed answer and mark, and nullable closed-set topic. Unknown model topics fail validation; legitimately unmapped items use `null`. |
| `Receipt` | `document_id`, `kid_id`, `confirmed_at`, confirmed item/topic references, `next_practice_date` | Immutable once committed; deterministically computed from the next unstarted round. Document disposition and confirmed evidence are retained after photo purge. |
| `Mission` | `kid_id`, `source_receipt_id`, practice date, ordered topic blocks and exercise IDs, `result_id?` | `started`, `completed`, `expired`; before start the client receives `waiting_for_confirmation` or `ready` without exercises. An existing started mission stays fixed. |
| `Exercise` | `mission_id`, `topic_id`, structured parameters, frozen `rule_version`, verifier/template versions and private `key_id`/key | Persisted and independently verified before publication; one ID and key per exercise. |
| `Attempt` | `exercise_id`, `mission_id`, normalized answer, frozen rule reference, `submitted_at`, `ordinal`, `verdict` | Durable submission with `correct` or `incorrect` verdict before feedback; replay returns the persisted verdict. Retry/hint/reveal follow the runner statechart. A dispute retains the frozen rule and verdict context. |
| `LedgerEntry` | `kid_id`, `cause_type`, `cause_id`, `idempotency_key`, `reward_policy_version`, integer `amount`, `committed_at`, committed `balance_after` | A committed entry is append-only. A rejected replay cannot append; compensation appends a separately keyed entry and respects the balance floor. |
| `ParentResult` | `mission_id`, `source_receipt_id`, `document_id`, `kid_id`, persisted attempt references and committed reward summary | Parent-only. Each source link resolves to the same family/kid and remains available after temporary content purge. |

| Route (relative to `/api/v1`) | Success | Rejection examples |
| --- | --- | --- |
| `POST /kids/{kid_id}/documents` | `202` with `document_id`, `photo_id`, `status`; requires the parent-approved final page | `422 unsafe_or_invalid_photo`; `409 duplicate_photo` with the original identity only to an authorized caller |
| `GET /documents/{document_id}` | `200` with status, draft when reviewable, and receipt link when confirmed | `404 not_found` after erasure or cross-family |
| `POST /documents/{document_id}/confirm` | `200` immutable receipt; request carries `draft_revision` | `409 stale_draft`, `409 draft_not_confirmable`, `410 photo_expired` for a known, unconfirmed expired document |
| `POST /documents/{document_id}/discard` | `200` discarded document; no receipt | `409 already_confirmed` |
| `GET /kid/practice` | `200` waiting/ready view or started mission summary | `401 unauthorized` for invalid, expired or consumed credentials as applicable |
| `POST /kid/missions` | `201` started mission or `200` persisted replay; date is server-resolved | `409 waiting_for_confirmation` |
| `GET /kid/missions/{mission_id}/progress` | `200` current prompt and phase, or the completed status and committed reward | `404 not_found` for another child or family |
| `POST /kid/missions/{mission_id}/exercises/{exercise_id}/attempts` | `201` attempt/verdict or `200` persisted replay | `409 mission_closed`, `409 idempotency_conflict`, `422 invalid_answer` |
| `GET /documents/{document_id}/result` | `200` linked result when committed; before completion `200` with `status: pending` on a confirmed document | `404 not_found` for unconfirmed, erased or unauthorized scope |
| `GET /kid/treasury` | `200` committed balance and the kid's ledger view | `401 unauthorized` |
| `POST /data/export` | `200` JSON download with family, parent, kid, consent, document, notice and reward history | `401 unauthorized` for invalid session or password; `403 forbidden` for kid credentials |
| `POST /data/delete` | `204` after family erasure commits | Same as export; retry with a deleted session returns `401` |

The completed response has `status: completed`. The result uses the mission ID
as its stable `result_id` and reports the number of exercises with a persisted
correct verdict. Attempt IDs are ordered by exercise and attempt phase. The
reward summary comes from the mission-completion ledger entry, whose ID is a
decimal string. Family export includes the receipt, mission, attempts, and
ledger entry; family erasure removes those sources.

Errors use `{ "code": <enum> }` and may add only documented typed fields.
No error echoes image bytes, personal data or model text. Erasure and exports
use the parent-authorized F-009 family scope; exports omit temporary photos
and raw drafts.

Both data operations require an active parent session and the current password
in the request body (`{"password": "…"}`). The session supplies the family
scope; the request accepts no target ID. Exports also omit credentials,
digests and replay keys. Erasure takes the same family lock as extraction
publication and removes the family and its owned rows, including temporary
database objects. Queued and finished jobs are deleted. An already claimed
job loses its family and photo identifiers immediately; the worker can still
acknowledge it by queue ID, and the sweep removes that anonymous record once
it finishes or its worker is gone. The worker must recheck the family under the lock before writing
anything. Each feature adding family data must extend the export and the
erasure dependency chain (or explicit cleanup) in the same PR.

## Transaction, replay and privacy invariants

- **Receive:** the client previews the whole page and removes EXIF before
  transfer. Hash the bytes actually received (not a client hash), independently
  sanitize on the server, and store/send only sanitized bytes. Deduplicate
  by `(family_id, received_sha256)` under a unique constraint. A duplicate
  disposes newly received bytes immediately, does not create a new job, and
  never substitutes for a retake. A delivery retry of the original request may
  return its existing IDs. Parent attestation is not automated OCR redaction.
- **Confirm:** accept only current, legible, complete, mapped drafts. Never
  fill an omission with a guess or manual problem entry. Parent confirmation,
  deterministic grading of the observed answer, durable confirmed items,
  gap/mastery inputs and receipt publication must have one logical commit
  boundary. Discard, expiry and confirmation race on the same terminal state.
  A correct item can seed practice without a fabricated error gap.
  The receipt keeps the graded item after temporary content is deleted. Its
  topic and incorrect verdict are the durable gap input; a correct verdict
  contributes only the confirmed topic. For M1's first mission the receipt's
  eligibility date is the current date in Europe/Berlin when confirmed.
- **Replay:** mutations carry an `Idempotency-Key` scoped by authenticated
  principal/family and operation. Same key and same normalized input returns
  the committed outcome; same key with changed input is `idempotency_conflict`.
  This complements natural uniqueness (one receipt per document, one default
  mission per kid/Berlin day, one reward per eligible cause), including retries
  with different request keys. Resolve concurrent results from committed state.
- **Expiry:** all transient reads and extraction commits fail at
  `uploaded_at + 1 hour` (DEC-020), even for a stalled job. The sweep removes
  temporary bytes and raw drafts at the earlier of that deadline or a scheduled
  terminal purge. Expiry discards the unconfirmed review, records one notice
  in the local M1 inbox and cannot publish a receipt. A retry or notification
  does not extend the clock. Purge leaves confirmed evidence and linked results.
- **Erasure:** fence worker commits and any temporary object publication against
  family deletion and photo expiry. Recheck the live family and eligible
  artifact in the write transaction; serialize deletion and publication so
  the losing operation cannot restore data. Remove family records and associated
  objects; old auth/replay keys, jobs and results cannot recover them.

## Extraction and mail ports

Define `ModelProvider.vision_extractor` behind `backend/app/services/llm/`.
The port takes a single server-sanitized page (media type and bytes), a
trusted received-byte digest for fixture lookup, and the pinned curriculum's
closed topic dictionary. Only the image and bounded task/schema context
belong in the outbound model request, not the digest, account IDs or
credentials from request data. Validate the output against the
[M1 extraction shape](fixtures/m1-a4-single-error/extraction.schema.v1.json)
and separately enforce the configured curriculum, version and closed topic
set. Refuse an invalid envelope. A schema-valid but incomplete envelope
is still ineligible for one-action confirmation. Separate transient/provider failures from
malformed responses and bound retries (at most two retries in total);
terminal failure surfaces discard/retake. No provider output writes a
confirmed record, verdict, reward or mastery directly.

- `vision_provider=fake`: match the trusted digest and pinned version and
  return the golden payload for the fixture; unknown inputs fail closed
  unless explicitly registered as separate synthetic cases. No network or
  credentials.
- `vision_provider=openai`: require configured model, project, endpoint and
  secret reference. Validate the same output schema; no automatic fallback.
  Before any live image call, independently record evidence for the **actual**
  project and region/base URL, account eligibility/contractual data controls,
  the exact endpoint and model's support for EU **image processing**, and
  retention/subprocessor settings against ADR-002. Record the sources, date,
  reviewer, and a redacted configuration/route match, with no secrets or image
  egress during verification. A region hostname, EU storage or zero retention
  alone is insufficient. Configuration changes invalidate mismatched evidence;
  unverifiable settings disable live image calls. Once approved, separately
  smoke test this exact adapter and route with the pinned synthetic sheet.
- Local auth uses an inspectable loopback-only mail sink, never external mail
  credentials. The app still issues, consumes and expires real tokens and
  checks authorization, PIN lockout and family scope. Prove valid use, expiry,
  reuse rejection and fail-closed deployment configuration; the local sink
  is unavailable in real-family configurations.

## Practice and focused proof

One confirmed item, correct or incorrect, seeds exactly **12 distinct numeric
exercises in one block for that topic**. Compare normalized operands so that
reordering `47 + 28` does not pass as a fresh item. Templates provide
parameters only. An independent exact SymPy verifier derives each key and
validates acceptance policy, numbers and suitability before publishing an
exercise. Each exercise, verifier key and attempt has its own identity.
No unrelated placement, photo problem repetition, unverified fallback or
provisional reward. Same-topic attempts do not create extra FSRS advances on
the same Berlin day. Atomic ledger application enforces source uniqueness,
policy bounds and the daily cap, including doubled/retried submissions.
F-028 disputes replay the frozen rule; compensation is append-only.

The child home exposes waiting, ready, or the saved mission summary. Starting
persists the selected receipt, Berlin practice date, ordered exercise identities,
and private verifier snapshots in one transaction. Re-entry and repeated start
return the persisted mission. The exercise runner and attempt submission are
separate slices. The child's treasury shows the committed balance.

Numeric attempt submissions carry `answer` and `phase` (1 for the first try,
2 for the retry). German decimal commas and grouped thousands are parsed
exactly; malformed input creates no attempt. The frozen integer rule compares
by value, and the persisted answer is an integer or a reduced fraction.
The same phase and normalized input replay the same recorded verdict; changing
input for a used key or phase conflicts. A second incorrect attempt reveals
the saved answer. The first resolved attempt for a topic on a Berlin date
records the daily scheduling input; subsequent attempts keep their own
verdicts without recording another daily review. The final resolved exercise
and its ledger grant commit together.

Prove both correct and incorrect confirmed inputs yield one 12-exercise topic
block and the parent result joins back to the same receipt/document. Cover
distinct normalized exercise structures and independent keys (PBT-002/004),
persisted attempts and rule replay (PBT-011), same-day scheduling (PBT-008),
and idempotent committed rewards (PBT-009/019/023); verify dispute remediation
and frozen-rule safety with PBT-014/018. Exercise invalid and
insufficient generation explicitly; neither can publish an unverified or
partially assembled first mission.

## Handoff to implementation issues

| Issues | Applicable pins and proof |
| --- | --- |
| [#26](https://github.com/nonvisual/knowdom/issues/26), [#38](https://github.com/nonvisual/knowdom/issues/38) | `DE-BB / taxonomy/v0.1`, `A4` and prerequisite definitions, worksheet and independent key. Prove exact-version lookup and eligible distinct exercises. |
| [#27](https://github.com/nonvisual/knowdom/issues/27)–[#30](https://github.com/nonvisual/knowdom/issues/30) | HTTP and persistence contract v1, family/kid scope and local mail; ledger cause and replay rules for #28. |
| [#31](https://github.com/nonvisual/knowdom/issues/31)–[#36](https://github.com/nonvisual/knowdom/issues/36) | Worksheet digest, `vision-extraction.v1` schema and fake output, HTTP/persistence v1 for ingest, and lifecycle and erasure rules. |
| [#37](https://github.com/nonvisual/knowdom/issues/37), [#39](https://github.com/nonvisual/knowdom/issues/39)–[#44](https://github.com/nonvisual/knowdom/issues/44) | HTTP/persistence v1, scoped identifiers, receipt through linked result, 12-exercise topic block and frozen rule versions. |
| [#45](https://github.com/nonvisual/knowdom/issues/45) | Pinned synthetic worksheet and provider contract; verify upload through parent review with on-device Ollama per DEC-028. |
| [#46](https://github.com/nonvisual/knowdom/issues/46) | Full worksheet, fake payload, contract and linked outcome. Prove the local journey and collect the milestone's deterministic and UI evidence. |

After maintainer review, link the exact reviewed commit, fixture path and
SHA-256, fake payload, and applicable contract versions in #18 and in each
dependent issue or PR before its implementation starts. Track local journey
proof and live synthetic provider proof separately.
