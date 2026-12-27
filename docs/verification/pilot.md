# Pilot safeguards

## Private MVP checks

For a quick check on your own machine, use a synthetic example or remove
identifying details from your own worksheet and use a local model. You
don't need a hosted environment, EU provider review or family trial paperwork.
Keep personal pages out of shared fixtures, reports, traces and screenshots.
Use synthetic inputs for CI, benchmarks and shared demonstrations. Keep
the app's deletion, access, exercise verification and grading checks on.

The boundary depends on where data goes. Sending a personal worksheet to
a remote model counts as hosted processing. Verify the EU route first.
Complete the rollout checklist before hosting the app for families or
inviting others to a trial. See the [decision](../decisions/DEC-I178-private-mvp-checks.md).

## Evaluating the family pilot

- Every published answer key must be correct. Track disputes (target ≤1% of
  verdicts), total verdicts, audit sample size, audit findings, dispute
  findings and deduplicated confirmed escapes separately. Add a regression
  within 48 hours for each escape. Detected escapes divided by total verdicts
  is a lower bound, not an estimate of the true rate.
- Pre-register reporting windows and the random audit method. A 1% audit
  cannot demonstrate the long-term ambition of ≤0.1% true escapes. Freeze
  feature work if detected escapes exceed 0.5% of verdicts after week 8.
- Evaluate complete, independently labelled documents for omissions, wrong
  answers, marks and topic mappings, abstentions and retakes. Report document
  and item counts by material and resolution. Set thresholds before reviewing
  results; narrow to printed tests first if extraction falls short.

## Required before real-family use

- [ ] Written parental consent per family (template reviewed)
- [ ] ConsentRecord entities complete and exportable
- [ ] Bake-off consent separately recorded and names masked in shared images
- [ ] Photo retention job verified against real artifacts
- [ ] EU-region inference provider and actual processing route confirmed (ADR-002 criteria); pre-upload identifier-free framing or on-device crop/mask demonstrated
- [ ] Hard upload+1-hour photo expiry verified with stalled extraction; late worker results after family erasure cannot recreate data
- [ ] Full document extraction evaluation, eligible-opportunity denominator, and schoolwork-to-practice-to-parent-result evidence recorded
- [ ] Postgres concurrent starts, retry submissions, and shared earn cap verified
- [ ] DPIA-lite document written and reviewed
- [ ] No third-party trackers / analytics without consent
- [ ] Data export + delete path for pilot families works (tested)
