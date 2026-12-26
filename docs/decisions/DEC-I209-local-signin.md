# DEC-I209-local-signin — Open sign-in on local frontend startup

2026-12-26 · Repository maintainer (fux) · [#209](https://github.com/nonvisual/knowdom/issues/209)

The local frontend repeatedly opened a placeholder even when the API was
ready. The maintainer chose to show parent sign-in and child pairing by
default on loopback instead of requiring a separate frontend flag each time.
Keep an explicit opt-out for the placeholder. API access, test fixtures,
network exposure and production builds retain their existing controls.
