# DEC-I166-retry-discarded-upload — Allow a new attempt after discard

2026-12-17 · Vladimir Fux · [#166](https://github.com/nonvisual/knowdom/issues/166)

A parent must be able to retry the same file when an earlier unconfirmed
upload has been discarded. Replace permanent duplicate blocking with a
fresh attempt after discard commits, whether by parent action or expiry
cleanup. Active and confirmed uploads remain duplicates. A fresh request
gets a new identity and the normal retention window; replaying an old
request still returns its original result.

Do not revive or delete the previous attempt. Retired jobs cannot write
to the new upload. Apply the change without rewriting saved history; if
retries have already created historical duplicates, recovering with the
old uniqueness policy must refuse rather than remove records.
