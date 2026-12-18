# DEC-I173-worker-provider-switch — Select worksheet vision in worker configuration

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173) · [PR #174](https://github.com/nonvisual/knowdom/pull/174)

The maintainer requested a normal worker switch between local and remote
vision. Use one env file and a worker restart rather than a separate CLI
or a model-specific worker. Keep model selection configurable. A reviewed
remote route must cover the endpoint and project credential, including every
model offered through that endpoint; the adapter does not require fixture
pins or per-model code changes within that reviewed deployment.

The existing EU-only processing, retention and failover requirements apply.
The public Nebius smoke is a separate synthetic test. This change does not
approve a remote deployment or authorize a live request.
