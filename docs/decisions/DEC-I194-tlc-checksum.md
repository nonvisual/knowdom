# DEC-I194-tlc-checksum — Accept the TLC build from revision cc8aa01

2026-12-25 · Vladimir Fux · [#194](https://github.com/nonvisual/knowdom/issues/194)

The upstream v1.8.0 asset changed again, blocking [#193](https://github.com/nonvisual/knowdom/pull/193).
The maintainer chose to update the checksum rather than host the previous JAR.
This supersedes the pin in [DEC-I190](DEC-I190-tlc-pin.md). The downloaded JAR
matches the official release metadata (SHA-256
`9b36e67cd0e1200c7c9cb7cb33ee3b23ace9df55d15e90a9a939f04a5a771ea1`).
Its manifest identifies the [upstream build](https://github.com/tlaplus/tlaplus/actions/runs/51657052861)
revision `cc8aa015febd8504d74f19b475da489848af9de9`.
Further replacements will block verification until reviewed.
