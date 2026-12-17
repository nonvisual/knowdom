# DEC-I152-partial-row-confirmation — Use rows the two reads agree on

2026-12-17 · Vladimir Fux · [#152](https://github.com/nonvisual/knowdom/issues/152)

Example 2 exposed a whole-page confirmation block when some rows could not
be read consistently. Refine DEC-I152-mixed-page-review: if the OCR reads
agree on some usable rows and find no evidence of missing page content,
let the parent confirm the agreed rows with a warning that other rows
were skipped. Skipped rows cannot supply practice. Still reject crops and
other explicit missing-content signals, as well as drafts with no usable
rows. This keeps usable evidence without asking parents to correct OCR.

A teacher mark is optional. When the reads agree on the task and written
answer but disagree on the mark, keep the answer and show the mark as
uncertain. A missing or uncertain mark alone cannot block confirmation.
