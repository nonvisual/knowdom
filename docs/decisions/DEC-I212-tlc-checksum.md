# DEC-I212-tlc-checksum — Accept the TLC build from revision 52a6ba2

2026-12-27 · Vladimir Fux · [#212](https://github.com/nonvisual/knowdom/issues/212)

The upstream v1.8.0 JAR changed, blocking model checks on [#207](https://github.com/nonvisual/knowdom/pull/207)
and [#211](https://github.com/nonvisual/knowdom/pull/211). The maintainer approved
pinning the verified replacement over hosting the previous build. This supersedes
[DEC-I194](DEC-I194-tlc-checksum.md).

The download matches the SHA-256 published for [asset 949717512](https://api.github.com/repos/tlaplus/tlaplus/releases/assets/949717512):
`660e7b331afbf57249801377f8352d12d953c838bf94e1dedd6b4c42bc6766c8`.
The manifest identifies [upstream build 52037982134](https://github.com/tlaplus/tlaplus/actions/runs/52037982134)
at `52a6ba2d8259ab43c365cc525d4f36e4da2986c9`. The build changes graph
recovery and integer division. Verify the models and all six counterexamples.
Any further replacement must pass review before CI can use it.
