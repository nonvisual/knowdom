# DEC-I173-nebius-browser-proof — Run the hosted synthetic browser proof

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173) · [PR #174](https://github.com/nonvisual/knowdom/pull/174)

The maintainer requested a live Nemotron browser run, from upload through
submitted answers and subsequent LLM advice, with a $2 budget. Compared with
the existing API-only smoke, this checks the actual browser and local worker
workflow. Treat $2 as cumulative, preserving the previous $1.28 in
reservations. Authorize one $0.32 vision request and one $0.32 advice request,
with no paid retries and no charge for a stage that never dispatches.

Use the isolated synthetic test stack and the existing pinned worksheet.
The test worker may forward only the canonical image after checking that the
uploaded page matches its pixels exactly. For advice, send only the verified
synthetic mission's topic and aggregate result counts. Validate the response
against a fixed set of practice suggestions and report the selection as test
evidence. The parent dashboard's existing deterministic advice is unaffected.
This grant covers only the test and does not activate a hosted worker or
approve a real worksheet processor.
