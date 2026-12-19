# DEC-I173-remove-runtime-evidence-reference — Keep deployment evidence out of worker settings

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173) · [PR #174](https://github.com/nonvisual/knowdom/pull/174)

The maintainer removed the EU evidence variable added in
DEC-I173-deployment-owned-provider. Requiring a nonempty string did not verify
the provider's processing location. Keep review evidence with the deployment
records instead. The operator remains responsible for EU processing, retention
and failover. Provider selection and HTTPS credential validation stay in the
worker configuration.
