# M1.01 — Worksheet fixture and boundary contracts

[Issue #18](https://github.com/nonvisual/knowdom/issues/18) · F-001 / F-025 / F-027 · Tier 3

Prepare the review package using the worksheet and Brandenburg curriculum from
[PR #17](https://github.com/nonvisual/knowdom/pull/17). The maintainer confirmed
Brandenburg for the MVP and asked that parents eventually be able to select a
different supported Bundesland. The M1 fixture and existing work keep their
original curriculum and version.

| Acceptance criterion | Evidence |
| --- | --- |
| Reproducible worksheet, key and reviewed curriculum | Recompute the PNG digest, independently solve the marked problem, and check the `A4` entry, prerequisite links and version. Maintainer review is required for the exact revision. |
| Versioned boundaries and linked 12-exercise outcome | Round-trip the fake extraction under its schema, reject invalid inputs, and trace the example from upload through confirmation, practice, attempt, ledger and result. |
| Pins reach dependent work before coding | Publish immutable asset and contract links after review; carry the applicable links into dependent issues or PRs as listed in the handoff. |

This package contains specifications and synthetic data. Runtime proof and the
live synthetic OpenAI smoke test belong to the downstream issues.

The existing `knowdom test` suite runs the worksheet checks. The test-only
JSON Schema validator checks the published Draft 2020-12 schema directly;
hand-written assertions alone would check individual examples without checking
that they satisfy the schema downstream implementations will receive.
