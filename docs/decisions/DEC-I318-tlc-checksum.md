# DEC-I318-tlc-checksum — Verify the second December 31 TLC build

2026-12-31 · Vladimir Fux · [#318](https://github.com/nonvisual/knowdom/issues/318)

The official TLC v1.8.0 download changed again at 14:52 UTC.
[Verification stopped before running the models](https://github.com/nonvisual/knowdom/actions/runs/52991377324/job/164074542359).
Vladimir approved the verified replacement, superseding the checksum in
[DEC-I307](DEC-I307-tlc-checksum.md). The [published asset](https://api.github.com/repos/tlaplus/tlaplus/releases/assets/978605354)
and a fresh download agree on SHA-256
`31fe0a81bb10c68f42b1a3fbfb9b3134122e866bfe6191869291b4d41a55191c`.
The manifest identifies revision `76957193632dfd942458f266b907ed32d591e4fd`,
which passed [upstream CI](https://github.com/tlaplus/tlaplus/actions/runs/52982094265).

Keeping the official download avoids maintaining a mirror. Pin only these
bytes so any further replacement stops verification for a new review.
