# DEC-I144-local-langfuse — Use self-hosted Langfuse for synthetic teacher traces

2026-12-17 · Vladimir Fux · [#144](https://github.com/nonvisual/knowdom/issues/144)

The local dashboard made it hard to follow a mission across model roles.
Use the already running self-hosted Langfuse UI rather than growing the
custom dashboard. Keep terminal reports. Export only explicitly enabled,
allowlisted synthetic run metadata over loopback OTLP. Join recent worksheet,
preparation and publication events without exporting the worksheet correlation
keys, payloads, learner identifiers or credentials. The bridge runs outside
the app processes so an observability outage cannot affect practice.
