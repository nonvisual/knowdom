# F-027: Hosted synthetic vision smoke

For uploads, use the [worksheet worker](../README.md#worksheet-vision-f-027).
The separate [#173](https://github.com/nonvisual/knowdom/issues/173) smoke
command accepts no arguments. It checks the exact bytes of the
[synthetic PNG](fixtures/m1-a4-single-error/worksheet.png) and sends only
that fixture with scope `DE-BB`, `taxonomy/v0.1`, `A4`.

## Configuration and approval

The [smoke route list](../backend/app/services/llm/hosted_vision_smoke.py)
ships empty. A dispatch requires an exact route approval, a verified project
price bound and an unused reservation. Record the account, processing location,
retention, failover and billing evidence before enabling a route. Public
[Nebius routing](https://docs.tokenfactory.nebius.com/legal/legal-quick-guide)
does not guarantee EU-only processing.

## Verification and cutover

In the Git-ignored `.env.nebius.local`, set `KNOWDOM_SMOKE_VISION_ENDPOINT`
to the full HTTPS Chat Completions URL, `KNOWDOM_SMOKE_VISION_MODEL` to the
model ID and `KNOWDOM_SMOKE_VISION_SECRET_REF` to the variable holding the key.
Switch between reviewed routes by changing those settings and the credential.

```sh
uv run --locked --env-file .env.nebius.local knowdom smoke-hosted-vision
```

Exit 0 means the validated reply matched the reference exactly. Failures
return 1 with redacted diagnostics. There are no redirects, retries or fallback.
Use one OS account and machine: `~/.knowdom-smoke-spend/` reserves the call
before dispatch, even if it times out. Keep the reservation. A new attempt
needs fresh approval. These limits apply only to the smoke command.

## Live result and model qualification

On 2026-12-18, [GLM-5.3-Flash](decisions/DEC-I173-nebius-diagnostic-retry.md)
exhausted 1,024 completion tokens. Nemotron initially failed schema validation,
then [hit the same limit](decisions/DEC-I173-nebius-nemotron-schema-retry.md).
With the narrow v1 schema and [4,096 tokens](decisions/DEC-I173-nebius-nemotron-completion-retry.md),
Nemotron matched the reference (2,372 input and 1,445 completion tokens,
estimated $0.00201). This result covers one synthetic addition. The worker
uses a different, multi-row transcription schema.

## Live browser proof

The [isolated F-001-m1 run](decisions/DEC-I173-nebius-browser-proof.md)
confirmed the pinned draft, submitted 12 answers and verified 11/12 and
10 coins after restart. A separate test-runner call selected a validated
practice tip from aggregate counts. Estimated combined cost: $0.00352;
cumulative reservations: $1.92.
