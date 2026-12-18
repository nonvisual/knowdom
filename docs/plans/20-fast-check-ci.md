# M1.03 — Fast check and CI

[Issue #20](https://github.com/nonvisual/knowdom/issues/20) · Infrastructure · Tier 3

The original timing limit below was superseded by [DEC-I168](../decisions/DEC-I168-fast-check-budget.md).

Extend the #19 driver so a failed local check fails the GitHub Actions job using
the same command. Report the duration on success or failure and enforce the
30-second limit on the fast gate after dependencies are installed. Run Gitleaks
against Git history and OSV-Scanner against both lockfiles in a separate blocking
job and expose that same audit locally. Keeping the network-dependent advisory
lookup separate keeps the fast gate usable offline with installed dependencies.
Use one lockfile scanner rather than separate npm and Python audit tools.

Prove the clean gate locally and in CI, and use isolated failing fixtures for
Python lint, Python types, TypeScript, Vite build, secret scanning and dependency
audit. Leave GitHub protection settings and merge automation to their own scope.
