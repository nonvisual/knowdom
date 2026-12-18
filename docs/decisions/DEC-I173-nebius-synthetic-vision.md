# DEC-I173-nebius-synthetic-vision — Start the hosted vision integration with Nebius

2026-12-18 · Vladimir Fux · [#173](https://github.com/nonvisual/knowdom/issues/173)

The maintainer directed implementation of Nebius Token Factory as the first
hosted vision integration, with an easy later move to an EU-only route. Instead
of staying local for all integration work or committing the application to a
production provider now, use a configurable OpenAI-compatible connection in a
separate smoke command that can send only the pinned synthetic worksheet.
Prove compatibility and configuration-only cutover with mocked endpoints.

This decision authorizes implementation and offline verification. Live smoke
execution requires separate approval for the exact route and any applicable
spend under [#103](https://github.com/nonvisual/knowdom/issues/103). DEC-028's
local verification and ADR-002's verified EU requirement for application
worksheet traffic still apply. The normal worker cannot select the public
Nebius smoke route.
