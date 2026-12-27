# DEC-I216-stack-review — Review an entire stack of atomic PRs once

2026-12-27 · Repository maintainer · [#216](https://github.com/nonvisual/knowdom/issues/216)

Waiting for approval between dependent changes interrupts development. Reviewing
only the last incremental diff hides earlier changes. Supersede DEC-004's
single-PR sequencing for related work: agents can build and verify atomic PRs
in order, then request one human review of the complete change against `main`.

Approval authorizes the agent to squash-merge the reviewed stack without another
prompt. The individual PRs remain as review history. Keep independent review,
evidence and human-owned decisions at every layer. Changes to the approved
revision require fresh approval.
