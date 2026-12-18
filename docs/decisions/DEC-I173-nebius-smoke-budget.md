# DEC-I173-nebius-smoke-budget — Cap the live Nebius smoke at $0.50

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173)

The maintainer approved the public Nebius Token Factory Chat Completions route
(`https://api.tokenfactory.nebius.com/v1/chat/completions`) with
`Qwen/Qwen3.8-27B` for the pinned synthetic worksheet only. The public route
currently lists US processing. Of the proposed alternatives ($0.50, $0.10, or
staying offline), the maintainer chose a one-time **$0.50 USD** cap on inference
usage across all attempts, including retries.

Capacity for each attempt must be reserved before dispatch; an uncertain
attempt stays reserved. Nebius budget notifications do not enforce this cap.
Use a project-scoped key supplied through Git-ignored local configuration.
This approval is limited to the local synthetic smoke. It does not select a
production processor or approve the ongoing paid worker policy in
[#103](https://github.com/nonvisual/knowdom/issues/103).
