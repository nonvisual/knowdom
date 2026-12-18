# DEC-I152-client-rollout — Ship the comparison API and client together

2026-12-17 · Vladimir Fux · [#152](https://github.com/nonvisual/knowdom/issues/152)

Ship the updated API and client together rather than negotiate capabilities
with older arithmetic-only clients. There are no active customers relying on
the old client, so an older client need not start or resume exercises against
the new API. This decision does not authorize deleting data. Reuse the legacy
arithmetic decoders where the new API reads existing history and frozen missions.

## Release and recovery runbook

Follow [DEC-I152-forward-recovery](DEC-I152-forward-recovery.md). Use one
maintenance window for the worker, API and web client; do not allow mixed
versions to serve traffic. Keep the existing database and secrets.

1. Pause incoming uploads, confirmations and practice writes. Drain or stop the
   old worker and leave queued jobs intact. Do not start a new writer yet.
2. Deploy and check the new API first so the reader is ready. Deploy the matching
   web client, and start only the matching worker against the same database.
   Reopen traffic with the new client and API together. No older-client
   negotiation is required.
3. Verify that an existing arithmetic receipt opens; then use a synthetic mixed
   worksheet to verify extraction, confirmation, practice and history before
   declaring the rollout healthy.

The worker writes `vision-extraction.v3` for **all** new extractions, even
arithmetic-only worksheets. The API can also write tagged comparison receipts and
frozen exercise parameters. The old API cannot read these formats. Returning to
the old binaries is only viable if no new-format writes could have happened. If
the new worker ran, the new API accepted writes, or operators cannot establish
whether either wrote, assume there are new-format records.

On failure after that point, pause writes and worker processing again. Deploy a
fix forward that keeps the current readers for v3 drafts, tagged receipts and
frozen exercises, and restart on the same database and queue. Reopen an existing
unexpired v3 draft and mixed receipt, check completed history or resume a saved
mission, and then resume traffic. Do not purge, downgrade or rewrite records to
make pre-comparison binaries usable. Normal draft expiry and photo retention
still apply.

Rehearse on isolated synthetic data with `knowdom test-postgres` (#152 checks
current readers reopening persisted drafts, tagged receipts, frozen retries and
completed history) and `knowdom e2e --flow F-002` (a fresh API process and a
reloaded browser reopen the persisted mixed worksheet and completed mixed session).
