# DEC-I152-revert-row-localization — Restore worksheet reading without row coordinates

2026-12-18 · Vladimir Fux · [#152](https://github.com/nonvisual/knowdom/issues/152) · [PR #163](https://github.com/nonvisual/knowdom/pull/163)

Restore the pre-localization OCR prompt and ordered two-read matcher. The
current local model did not reliably report coordinates, and requiring them
kept none of the 16 usable rows on the live benchmark. Do not require or
collect row coordinates. Keep checking that the two reads agree on the
printed task and written answer; the ordered matcher can still confuse
identical printed tasks when the reads omit different rows. Accept that
limitation and keep parent review before practice.

This supersedes only the physical-location requirement in
[DEC-I152-confirm-readable-partial-pages](DEC-I152-confirm-readable-partial-pages.md).
Keep usable saved and newly scanned rows confirmable despite coverage
warnings, and keep teacher marks advisory.
