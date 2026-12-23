# DEC-I186-pillow-pin — Temporarily build Pillow from the upstream fix

2026-12-23 · Vladimir Fux · [#186](https://github.com/nonvisual/knowdom/issues/186) · [PR #185](https://github.com/nonvisual/knowdom/pull/185)

The audit flags GHSA-rr9w-vmjp-9cg9 through Pillow 13.0.0, the latest
PyPI release. Rather than wait for a release or waive the advisory, the
maintainer authorized pinning the [upstream fix](https://github.com/python-pillow/Pillow/pull/10641)
at `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08` in a separate PR.
This requires Git and native image libraries for source builds. Verify the
locked source identity, audit coverage and image behavior before merge.
Return to published wheels once a fixed release is available and verified.
Source builds can change the encoded PNG bytes even for identical pixels.
Regenerate the benchmark baseline before comparing prompts across this change.
