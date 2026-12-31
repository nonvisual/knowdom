# DEC-I307-tlc-checksum — Verify the December 31 TLC build

2026-12-31 · Vladimir Fux · [#307](https://github.com/nonvisual/knowdom/issues/307)

The upstream v1.8.0 download changed and [blocked model checking on #304](https://github.com/nonvisual/knowdom/actions/runs/52942747982/job/163912777916).
Vladimir approved the December 31 build, superseding the checksum in
[DEC-I213](DEC-I213-tlc-checksum.md). The [release asset](https://api.github.com/repos/tlaplus/tlaplus/releases/assets/975008454)
and local download agree on SHA-256
`649f217632db06cd5ae2f6e4fc82a0ea0872e6471f7b6b59fe19a3e02db5abdf`.
The manifest identifies revision `209da27a13060a651238403573b68ee32f2cd952`,
which passed [upstream CI](https://github.com/tlaplus/tlaplus/actions/runs/52869295990).

Keeping the official download avoids maintaining a mirror. CI accepts only
this exact build and will stop for review if the file changes again.
