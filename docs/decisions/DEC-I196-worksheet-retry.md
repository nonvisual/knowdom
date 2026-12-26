# DEC-I196-worksheet-retry — Retry a failed worksheet while the upload is retained

2026-12-25 · Vladimir Fux · [#196](https://github.com/nonvisual/knowdom/issues/196)

Three failed reads in 46.5 seconds left a parent facing an unavailable draft.
Rather than require another upload or keep a local workaround, use a configurable
120-second remote socket timeout and 16,384 completion tokens by default.
Keep three automatic attempts with backoff and let the parent explicitly retry
a failed extraction before expiry. This can increase wait time and provider
spend. Keep the original deletion deadline, validation and two-read checks.

The local comparison also exposed a pattern mismatch. For OpenAI, send the
same constraints as the synthetic benchmark rather than stripping them from
the request. Other compatible providers still need the reduced schema.
