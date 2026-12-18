# F-027: Hosted synthetic vision smoke

[#173](https://github.com/nonvisual/knowdom/issues/173) starts with Nebius Token
Factory as the first approved synthetic hosted route, not yet enabled. The
worker still uses local `ollama` or `fake` for synthetic extraction. The
existing OpenAI EU route gate is separate and unchanged. This command neither
reads uploads nor writes a draft or any other application state.

## Configuration and approval

The command takes no arguments. It sends exactly the checked-in
[`m1-a4-single-error/worksheet.png`](fixtures/m1-a4-single-error/worksheet.png)
after checking the SHA-256 of the actual bytes. It never accepts a path, a
caller-supplied digest, or a pixel match. The scope is fixed to `DE-BB`,
`taxonomy/v0.1`, and `A4`.

| Environment variable | Required value |
| --- | --- |
| `KNOWDOM_SMOKE_VISION_ENDPOINT` | Full reviewed HTTPS Chat Completions URL, including its `/chat/completions` path. Use a lowercase DNS hostname on the default port, without user info, query or fragment. |
| `KNOWDOM_SMOKE_VISION_MODEL` | Exact reviewed vision model ID. There is no default. |
| `KNOWDOM_SMOKE_VISION_SECRET_REF` | Name of an environment variable that holds the route's bearer key; not the key itself. |

Use a project-scoped key from the approved secret source. Never put it in a
command line, tracked file or evidence artifact. For local setup, put these
settings in the already Git-ignored `.env.nebius.local` at the repository root
and add the actual `NEBIUS_API_KEY` there privately. Restrict its permissions
to your account (for example `chmod 600 .env.nebius.local`).

```sh
KNOWDOM_SMOKE_VISION_ENDPOINT=https://api.tokenfactory.nebius.com/v1/chat/completions
KNOWDOM_SMOKE_VISION_MODEL=zai-org/GLM-5.3-Flash
KNOWDOM_SMOKE_VISION_SECRET_REF=NEBIUS_API_KEY
NEBIUS_API_KEY=
```

The maintainer approved only this exact public route (currently cataloged in
the US) and the pinned fixture, with a one-time **$0.50 USD** cap on inference usage under
[DEC-I173-nebius-smoke-budget](decisions/DEC-I173-nebius-smoke-budget.md) and
[DEC-I173-nebius-glm-smoke](decisions/DEC-I173-nebius-glm-smoke.md).
The [smoke route list](../backend/app/services/llm/hosted_vision_smoke.py) is
shipped empty: environment settings by themselves cannot allow egress.
Before enabling it, record the exact account/project behind the credential
reference, processing location, retention, failover behavior, and a verified
billing bound for that project and route. Keep the credential reference bound
to the reviewed account/project when rotating its key. Neither a regional
public Nebius hostname nor `store: false` proves EU-only processing or
non-retention. The [Nebius Legal Quick Guide](https://docs.tokenfactory.nebius.com/legal/legal-quick-guide)
describes dynamic public processing and Finland retention for speculative
decoding by default unless the organization enables zero data retention.
Verify the reviewed project's actual settings.

## Verification and cutover

Only after the route and billing evidence gates are satisfied, run from the
source checkout:

```sh
uv run --locked --env-file .env.nebius.local knowdom smoke-hosted-vision
```

Exit `0` confirms that the validated response matched the checked-in extraction
reference. Exit `1` means configuration, fixture, transport or response did not
pass; no response body or credential is printed. Do not enable HTTP request
debugging or include image, request or response bodies in evidence. The command
does not follow redirects, switch routes or retry hosted requests. Before
transport it durably reserves the single dispatch in the OS account's home
directory, in `.knowdom-smoke-spend/dec-i173-nebius-once`. Use one designated
account and local filesystem on one machine; this is not a shared ledger or
a provider-side budget control. The reservation is retained on success,
timeout, malformed output, or any uncertain dispatch. Do not delete it, change
accounts, or switch machines to get another attempt. Another attempt requires
new explicit maintainer approval.

The offline tests route the actual CLI through mocked HTTPS for two distinct
endpoints. To cut over operationally, select a separately approved compatible
endpoint, model and secret reference by changing only those settings and the
credential. If the route is not yet listed, review and add its authorization
first; it is not an environment override. A different protocol needs its own
adapter behind `ModelProvider`. To roll back, stop invoking the smoke command,
remove its environment settings and revoke its credential as appropriate.
Continue local worksheet inference with `KNOWDOM_VISION_PROVIDER=ollama` on the
worker (or `fake` for the pinned synthetic workflow). There is no automatic
fallback.

## Live result and model qualification

[Nebius's API introduction](https://docs.tokenfactory.nebius.com/api-reference/introduction)
documents the compatible wire protocol. Its [GLM-5.3-Flash model page](https://nebius.com/models/zai-org/GLM-5.3-Flash)
advertises image input and structured output, and its
[public catalog API](https://tokenfactory.nebius.com/api/public/models_info)
listed the model as `image2text` in `us-north1` with `max_model_len=1048576`
at the time of this offline check. This does not prove that the model accepts
an inline PNG and Knowdom's strict extraction schema together.

The model page advertises uncached input at $0.15/M and output at $0.50/M.
Using the catalog's maximum of 1,048,576 input tokens and the
[API's completion limit](https://api.tokenfactory.nebius.com/openapi.json)
of 1,024 *as set by this client*, inclusive of reasoning, gives an estimated
maximum of **$0.1577984**, rounded up to a **$0.16** reservation. The approval
allows one dispatch. The exact Nebius request sets `service_tier: default`
to avoid the API's automatic OverLimit tier, and requests one completion.
On 2026-12-18, the [maintainer authorized one local dispatch](decisions/DEC-I173-nebius-live-dispatch.md)
using the supplied project key at standard public rates. Nebius returned
HTTP 200, but the response failed Knowdom's extraction validation. The
response body was not retained, so this run does not identify which contract
check failed. The reservation remains in place and no second request was sent.
The shipped route list stays empty. This result confirms the connection but
does not qualify GLM-5.3-Flash for worksheet extraction.

The [approved diagnostic retry](decisions/DEC-I173-nebius-diagnostic-retry.md)
used the same request and returned HTTP 200 with `finish_reason: length`,
2,275 prompt tokens, 1,024 completion tokens, and zero characters of answer
content. It reached the completion limit before producing worksheet JSON.
The first reply was not retained, so this does not establish its exact result.
Both $0.16 reservations remain in place.

The maintainer selected [Nemotron 3.5 Super VL](decisions/DEC-I173-nebius-nemotron-candidate.md)
as the next candidate and [approved one test under a $0.64 total cap](decisions/DEC-I173-nebius-nemotron-dispatch.md).
The test returned HTTP 200 and `finish_reason: stop`, with 470 characters of
answer content, 1,770 prompt tokens, and 343 completion tokens. The response
passed Chat Completions envelope validation but failed the worksheet schema
with missing fields, extra fields, literal mismatches, and a value error.
Only these redacted diagnostics were retained, so the exact fields and
transcription accuracy are unknown. All three reservations remain in place.

The smoke now requests only the v1 single-column-addition contract, both in
`response_format` and in the prompt, as recommended by
[Nebius's structured-output guide](https://docs.tokenfactory.nebius.com/ai-models-inference/json).
Validation reports known schema paths and error codes; unexpected field names
and response values are omitted. The reply must still match the checked-in
reference exactly. Mocked tests cover this contract and redaction. Nebius
[lists structured output for Nemotron](https://nebius.com/models/nvidia/Nemotron-3.5-Super-VL),
but does not document strict enforcement for this image request.

The [approved verification run](decisions/DEC-I173-nebius-nemotron-schema-retry.md)
returned HTTP 200 with `finish_reason: length`, 2,372 prompt tokens, and
1,024 completion tokens. It returned no string answer, so worksheet
validation did not run. The estimated charge at published rates is $0.0016332.

The [next approved run](decisions/DEC-I173-nebius-nemotron-completion-retry.md)
used the same pinned fixture, schema and prompt with a one-time increase to
4,096 completion tokens. At the same rates and input ceiling that still
requires a $0.32 reservation. Nebius returned HTTP 200 and
`finish_reason: stop`, with 2,372 prompt tokens, 1,445 completion tokens, and
450 answer characters. The reply passed validation and matched the pinned
reference exactly. The estimated charge is $0.0020121; all five reservations
totaling $1.28 remain in place. This qualifies Nemotron for this synthetic
fixture with the tested request settings.

## Live browser proof

The [separately approved browser proof](decisions/DEC-I173-nebius-browser-proof.md)
ran the existing `F-001-m1` Playwright flow against an isolated local stack.
The test worker checked the uploaded image against the pinned pixels before
sending the canonical fixture to Nemotron. The draft matched the reference:
`47 + 28 = 65`, marked incorrect. The parent confirmed it in the browser,
then the test submitted answers for all 12 exercises. The parent result showed
11 of 12 correct and 10 coins; the result survived a stack restart. The
existing proof also checked the stored attempts, dispute, family isolation
and erasure.

After verifying that result, the proof sent only the topic and counts to a
second live Nemotron call and validated its structured response. Nemotron
selected checking the carry: “After adding the ones, check whether you need
to carry a ten. Try two short column additions.” This was a separate step in
the test runner, not a feature in the parent dashboard.

Nebius reported 2,372 input and 2,641 completion tokens for vision, and 129
input and 435 completion tokens for advice. Estimated combined charge:
$0.0035187 at published rates. Two $0.32 reservations were added, bringing
the cumulative reserved total to $1.92 under the $2 cap.

This smoke does not qualify a production processor. Real worksheet traffic
remains blocked until the exact EU route passes a separate review of processing
location, retention and failover, the existing image-sanitization requirements
are met, and application activation is separately approved.
