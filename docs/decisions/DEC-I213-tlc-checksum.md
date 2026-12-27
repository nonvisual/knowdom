# DEC-I213-tlc-checksum — Verify the December 27 TLC build

2026-12-27 · Vladimir Fux · [#213](https://github.com/nonvisual/knowdom/issues/213)

The upstream v1.8.0 asset changed on December 27. Two runs of
[PR #197](https://github.com/nonvisual/knowdom/pull/197) stopped before model
checking. Continue using the official build with one exact checksum, as in
[DEC-I194](DEC-I194-tlc-checksum.md), and supersede its previous pin.
The [release asset](https://api.github.com/repos/tlaplus/tlaplus/releases/assets/949717512)
and download agree on SHA-256
`660e7b331afbf57249801377f8352d12d953c838bf94e1dedd6b4c42bc6766c8`.
The manifest matches [upstream CI](https://github.com/tlaplus/tlaplus/actions/runs/52037982134)
revision `52a6ba2d8259ab43c365cc525d4f36e4da2986c9`. Hosting a separate copy
would avoid future replacements but adds maintenance. Further changes to the
upstream file will still stop CI for review.
