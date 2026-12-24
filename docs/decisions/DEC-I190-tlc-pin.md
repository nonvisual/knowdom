# DEC-I190-tlc-pin — Accept the December 24 TLC build

2026-12-24 · Vladimir Fux · [#190](https://github.com/nonvisual/knowdom/issues/190)

The upstream v1.8.0 URL changed bytes, blocking [#185](https://github.com/nonvisual/knowdom/pull/185).
Use the official replacement rather than hosting a copy. The [build log](https://github.com/tlaplus/tlaplus/actions/runs/51476624397/job/159078787069),
release metadata and downloaded JAR agree on SHA-256
`146093074e502bcb04763af8c32bb70d29f7ce7bc1a0f1107b139725385dcf89`,
and the manifest identifies the same revision as the build (`8650790`).
This restores verification with a single pin change. A future upstream
replacement will block CI again until reviewed.
