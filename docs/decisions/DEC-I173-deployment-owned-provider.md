# DEC-I173-deployment-owned-provider — Configure the deployed worker's provider

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173) · [PR #174](https://github.com/nonvisual/knowdom/pull/174)

The maintainer clarified that provider selection is an operator decision for
the deployed app, not a local test switch. Supersede the application-owned
deployment list in DEC-I173-worker-provider-switch. The worker takes its
provider, model, endpoint and credential reference from deployment
configuration. Restart the worker to apply a change; no code or build change
is needed.

The operator supplies the review reference alongside that deployment's
endpoint and credential. The reference covers processing location, retention
and failover. The worker checks that a reference is configured but cannot
verify geography from an HTTPS URL. The EU-only requirement is unchanged.
This decision does not authorize an inference request.
