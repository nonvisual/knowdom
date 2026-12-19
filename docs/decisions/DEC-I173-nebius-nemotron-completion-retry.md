# DEC-I173-nebius-nemotron-completion-retry — Allow one longer completion

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173) · [PR #174](https://github.com/nonvisual/knowdom/pull/174)

The narrowed v1 request used all 1,024 completion tokens without returning
worksheet JSON. Rather than switching models or leaving the updated schema
untested, the maintainer approved the proposed one-attempt retry at 4,096
completion tokens with another $0.32 reservation. The four previous
reservations remain, making the cumulative cap $1.28.

Use the same model, public endpoint, project credential, standard service tier,
schema and pinned synthetic worksheet. Keep only redacted diagnostics and leave
the shipped route list empty.
