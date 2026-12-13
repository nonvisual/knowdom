# M1.05 — Frontend boundaries and locale parity (F-029)

[Issue #22](https://github.com/nonvisual/knowdom/issues/22) · Tier 3

Extend the shared check driver with ESLint, a `de`/`en` key check and source
hygiene checks. ESLint owns frontend import directions, network calls, effect
hooks and visible literals; TypeScript still owns strict type checking. Use
the TypeScript parser to find literal translation calls rather than searching
source text with regular expressions.

Put translations in shared locale catalogs, keep German math notation
independent of interface language, and use the existing bootstrap page as the
two-locale smoke route. Generate TypeScript types from the FastAPI OpenAPI schema
and check for drift. Use a Zod-validated client for the existing health probe
instead of trusting a type assertion on the response. No product routes or new
state patterns. Use Vitest with Vite's normal transform rather than a second React
build system.

Proof: render the bootstrap component in both locales, check fixed German
notation and response validation, exercise negative lint/locale/hygiene
fixtures, and rerun the clean gate and infrastructure smoke.
Record the same two-locale bootstrap route with Playwright for the independent
UI proof. This flow only covers F-029; product journeys remain separate.

Maintainer follow-up (DEC-011): CI runs Python tests, frontend tests, and the
Postgres-backed smoke in a Tests job independent of lint and audit. Confirm the
actual commands and test counts from its logs. Update the reviewer contract to
require explicit accounting for missing or unexecuted tests.
