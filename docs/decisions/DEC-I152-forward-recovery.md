# DEC-I152-forward-recovery — Recover without older app versions

2026-12-17 · Vladimir Fux · [#152](https://github.com/nonvisual/knowdom/issues/152)

The API, worker, and client ship together; older app versions are not
supported. Once a new-format record may have been written, recover by
deploying a fix that still reads the new records. Reverting to pre-comparison
binaries could leave drafts, receipts, and missions unreadable. Keep those
records intact during recovery.

See the [independent review](https://github.com/nonvisual/knowdom/pull/163#issuecomment-7810604110).
