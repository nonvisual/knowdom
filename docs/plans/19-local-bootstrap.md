# M1.02 — Local service bootstrap

[Issue #19](https://github.com/nonvisual/knowdom/issues/19) · Infrastructure · Tier 3

From a clean checkout, start persistent Docker Postgres and run migrations through
`knowdom`, then run the FastAPI API, Vite/React frontend, and Procrastinate worker as
separate foreground processes. This implements ADR-001, ADR-003 and DEC-010. There
are no domain tables, business routes, provider integrations, or seeded fixtures.

1. Add locked backend/frontend dependencies and documented loopback defaults.
2. Keep the application migration baseline empty. Manage Procrastinate's required
   infrastructure schema in a separate reversible revision. Use Alembic with
   SQLAlchemy rather than inventing a SQL revision runner or creating schema on
   service startup.
3. Use `/health` for API liveness and `/ready` for database and schema readiness
   (HTTP 503 with a stable failure reason). Run the same preflight at worker start;
   API liveness remains available during database outages.
4. Prove the contract on a fresh isolated Compose project through `knowdom smoke`:

   | Requirement | Proof |
   | --- | --- |
   | Clean startup without provider credentials | Start all four services with OpenAI and external-mail environment removed; load the frontend and check API health/readiness and worker startup. |
   | Observable migration and readiness failures | Check readiness before migration and during an outage, require a nonzero migration/worker start on failed dependencies, and run upgrade → downgrade → upgrade. |
   | Persistence across restart | Store an isolated test marker and restart services, recreating the Postgres container against the same named volume; verify the marker remains. |

Run the bootstrap static checks and smoke on the PR head. Exercise, product E2E,
and TLC proof require generators, product flows, and specs outside this issue.
Dependency manifests and migrations require independent review and human approval.
