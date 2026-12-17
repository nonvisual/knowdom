# DEC-I152-client-rollout — Ship the comparison API and client together

2026-12-17 · Vladimir Fux · [#152](https://github.com/nonvisual/knowdom/issues/152)

Ship the updated API and client together rather than negotiate capabilities
with older arithmetic-only clients. There are no active customers relying on
the old client, so an older client need not start or resume exercises against
the new API. This decision does not authorize deleting data. Reuse the legacy
arithmetic decoders where the new API reads existing history and frozen missions.
