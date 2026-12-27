# DEC-I196-parser-release-proof — Require a real worksheet reader before release

2026-12-25 · Vladimir Fux · [#196](https://github.com/nonvisual/knowdom/issues/196) · [PR #197](https://github.com/nonvisual/knowdom/pull/197)

The browser fixture and separate model benchmark both passed while the
running application failed on a longer page. The maintainer requires a
real-model browser run with the production worker and intended settings
before releasing parser changes. Keep the deterministic PR suite as well;
it cannot substitute for this proof. Require fresh evidence for each target
provider. A missing model, incomplete result or missing evidence blocks
release. Hosted runs remain operator-initiated with synthetic data and
separate spend and route authorization, never from untrusted PR automation.
