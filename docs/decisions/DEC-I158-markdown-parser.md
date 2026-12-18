# DEC-I158-markdown-parser — Parse briefing sections with markdown-it-py

2026-12-18 · Vladimir Fux · [#158](https://github.com/nonvisual/knowdom/issues/158) · [PR #165](https://github.com/nonvisual/knowdom/pull/165)

Repeated fixes to the line scanner still confused quoted examples, comments
and code with real requirements. The maintainer [approved](https://github.com/nonvisual/knowdom/issues/158#issuecomment-7831830297) using a maintained
Markdown parser instead of adding more scanner rules. Declare markdown-it-py,
already in the lockfile, as a direct dependency. Use its tokens and source
positions to classify text, keeping the original issue lines for display.
The CLI must not render or execute issue markup. Dependency changes require
Tier 3 review.
