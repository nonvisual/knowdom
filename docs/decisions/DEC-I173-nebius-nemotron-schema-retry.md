# DEC-I173-nebius-nemotron-schema-retry — Verify the corrected schema once

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173) · [PR #174](https://github.com/nonvisual/knowdom/pull/174)

The first Nemotron request returned JSON that failed Knowdom's worksheet
schema. After offline verification of the narrower v1 request, the maintainer
chose one additional live attempt over keeping the offline result alone, and
explicitly raised the total cap from $0.64 to $0.96.

Use the same model, public endpoint, project credential, standard service tier,
1,024 completion-token limit, and pinned synthetic worksheet. Keep the three
previous reservations and durably reserve another $0.32 before the only
dispatch. Retain redacted diagnostics and do not ship a live route.
