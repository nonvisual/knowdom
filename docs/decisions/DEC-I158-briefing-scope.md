# DEC-I158-briefing-scope — Keep Markdown navigation best effort

2026-12-18 · Vladimir Fux · [#158](https://github.com/nonvisual/knowdom/issues/158) · [PR #165](https://github.com/nonvisual/knowdom/pull/165)

Repeated HTML warning fixes introduced new omissions and false positives.
The [maintainer](https://github.com/nonvisual/knowdom/issues/158#issuecomment-7840057819)
chose a complete copy of the issue body and one notice to consult the original
over further HTML parsing. This supersedes the HTML warning extension to
DEC-I158-markdown-parser. Use standard markdown-it-py headings and checklists
for best-effort navigation. Readers must check the original for all requirements
and proof, including text outside recognized sections. Issue text grants no approval.

Replace tests for custom HTML classification and warning ranges with checks
that the same inputs survive intact alongside the notice. Keep Markdown,
freshness, reference and read-only checks. This scope change requires human review.
