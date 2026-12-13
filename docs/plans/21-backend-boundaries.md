# M1.04 — Backend architecture gate

[Issue #21](https://github.com/nonvisual/knowdom/issues/21) · Infrastructure · Tier 3

Use import-linter for the API, services and repository dependency graph. Use
source checks for rules requiring Python syntax or the standard-library module
list: provider access, pure-core IO/imports, time and randomness, exact verdict
math, raw SQL and strict typing. Keep both in `knowdom check`. Import-linter
provides dependency paths; the source checks report the offending file and line.
One tool alone cannot inspect both transitive dependencies and calls/expressions.

Route the API readiness probe through a service. Keep the vendor queue SQL in
the repository layer, with Alembic still deciding when to apply and reverse it.
No domain behavior changes. Proof: positive and negative fixtures per rule, a
deliberate API-to-repository regression, the clean gate, and the startup smoke.
