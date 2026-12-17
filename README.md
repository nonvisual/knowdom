# Synthetic evidence for PR #148

Tested source: `d7873a0e845b7eb28197dfd7ae5a4ed98bfb17665845cf24e771728bfecce2d2`.
[Sanitized stdout](live.txt) includes identity tuples (role, model, digest, Ollama version) from model calls on each publication or linked worker trace. F-012 uses the pinned fake worksheet worker. The two F-001-m1 runs use real vision. Four separate loopback processes, cloud disabled. The outage harness substituted a bound, non-listening generator port and asserted zero persisted model items instead of 12. No successful practice-role inference is claimed for that run.

Playwright child-view excerpts exclude sign-in and pairing; PNGs and silent MP4s re-encoded without source metadata. Item origin is checked in Postgres, not inferred from pixels.

- [Fresh and Reinforcement](F-012.mp4) · [Fresh](F-012-mission-choice-fresh.png) · [Reinforcement](F-012-mission-choice-reinforcement.png)
- [Prepared Fresh](F-001-m1.mp4) · [reward](F-001-m1-runner-reward.png)
- [Generator outage](outage.mp4) · [reward](outage-runner-reward.png)

## Disposable Langfuse 4.72.0 operator verification

A separate Compose project published only 127.0.0.1:33348, with signup disabled, one user and one project. Anonymous v2 observations returned 401; operator returned 200. The harness enabled synthetic timestamps in both services and captured validated events from both streams. In follow mode it replaced the first outbound credential with an invalid one (401); the identical payload retried successfully, with HTTP 200 on all three accepted requests. Authenticated v2 observation readback matched the complete expected span IDs including one root each (13 Fresh, 17 Reinforcement, 13 prepared Fresh). Input, output, user and session fields were empty and raw link values absent.

Real Ollama logs showed 4 teacher, 6 generator, 10 reviewer and 8 vision chat POSTs. Checks for payload fields, synthetic email, worksheet expression, image signature and identifier fields found no matches. Prompt timing and cache counters were present. This is a sample check, not a guarantee about other builds or logging configurations.

After verification the trial was removed with `docker-compose -p kdtrial148 down -v`. Zero project containers or volumes remained. Temporary API/worker events, provider logs, raw stdout and credentials were removed; a directory search found no remaining logs or .env. The separate pre-existing service returned HTTP 200 after cleanup.
