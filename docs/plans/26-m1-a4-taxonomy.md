# M1.09 — Serve the reviewed A4 taxonomy subset

[#26](https://github.com/nonvisual/knowdom/issues/26) · F-025 · Tier 3

Use the [accepted M1.01 pins](https://github.com/nonvisual/knowdom/issues/18#issuecomment-7675696702)
as the single source. Keep the approved JSON unchanged. Load the packaged subset
for an exact curriculum and version; expose immutable topic definitions and
numeric constraints to extraction and exercise callers. Keep reserved IDs out of
lookup and preserve A1/A3 as prerequisite definitions without numeric templates.

Validate the JSON shape, integer bounds, unique topic IDs and prerequisite DAG
as part of loading. Reject unsupported curriculum/version pairs rather than
substituting current data. Do not add endpoints, curriculum coverage, or consumers.

Run the existing `knowdom` gates. Use the independent Tests job to demonstrate
lookup from the pinned extraction fixture, schema/version round trips, and
rejection of unknown IDs, invalid constraints, and invalid prerequisite edges.
Report unavailable feature suites in the PR and request independent review.
