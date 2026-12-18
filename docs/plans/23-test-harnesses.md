# M1.06 — Property, Postgres and Playwright test harnesses

[Issue #23](https://github.com/nonvisual/knowdom/issues/23) · Infrastructure · Tier 3

The original timing limit below was superseded by [DEC-I168](../decisions/DEC-I168-fast-check-budget.md).

1. Run bounded Hypothesis and fast-check profiles in `knowdom check`. Print one
   replay seed and pass it to both runners. Exercise generated data with an
   injected UTC clock and seeded random generator in a smoke test. Use pytest's
   public seed/profile flags rather than per-test seed wrappers or Hypothesis internals.
2. Reuse the local Compose Postgres configuration in a disposable project with a
   separate port and volume. Run migrated database fixtures through independent
   connections; prove concurrent writes contend on a real constraint, and prove
   a second fixture sees none of the first fixture's writes.
3. Expose a synthetic browser smoke through `knowdom e2e --flow`. Use a shared
   Playwright fixture to fail on console errors and uncaught exceptions, retain
   trace, screenshot and DOM on failure, and record video. Run the clean flow and
   a deliberate console error in CI; verify that the latter fails for the expected
   reason and publishes readable artifacts.

Keep the fast gate under 30 seconds; run Docker and Chromium in a separate CI
job. Evidence: replay the same nondefault seed, check isolated Postgres writes
and teardown, and inspect the deliberate-failure output and artifact bundle.
No domain properties or milestone journey are included.
