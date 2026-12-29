# Parent dashboard · F-003

[Decision DEC-033](09-decision-log.md#dec-033--give-parents-session-results-and-progress-advice) · [Plan #86](https://github.com/nonvisual/knowdom/issues/86).
Dashboard reference for the worksheet-based app.

## 1. Find and understand a session · [#89](https://github.com/nonvisual/knowdom/issues/89)

After setup, parents land on **Dashboard**. Show the latest result and recent
history together. As later stages ship, lead with the progress summary, a
success to celebrate, tomorrow's plan and the calendar.

| Navigation | Parent action |
| --- | --- |
| Dashboard | Check progress at a glance and open a session. |
| Worksheets | Upload, review and revisit confirmed worksheet records. |
| Practice history | Browse all sessions by date, newest first. |
| Settings | Manage the child profile, PIN, pairing and language. |

Show one result per mission, even when several worksheets supplied exercises.
Show the date, status, completion count, coins earned and a concise breakdown
by skill, including separate rows for neighbouring tens, hundreds and
thousands. Count each resolved exercise once: **first try**, **correct
after retry**, **with help** or **answer revealed**. A worked mental
arithmetic example uses a different calculation, so it counts as help, not
as a reveal. The results describe final answers, not which steps the child used.

Show retries and reveals first. Expand to see every calculation, submitted
answers in order and correct answer, including remainders. Keep worksheet
marks separate. Parents never adjudicate disputes.

Distinguish not started, in progress and complete. If results are unavailable,
offer retry instead of showing zero performance.

## 2. Understand practice habits · [#90](https://github.com/nonvisual/knowdom/issues/90)

Show active minutes alongside results. Mark practice days on a rolling
30-day calendar. Select a day to see session count and active minutes.
Timing starts when an exercise appears, pauses after 60 seconds without
interaction or immediately when backgrounded, and resumes on interaction
in the foreground. Missing measurements are unknown, not zero.

## 3. Explain progress · [#91](https://github.com/nonvisual/knowdom/issues/91)

After every completion, show saved results immediately. Refresh the last
30 days of insights in the background. Keep the previous summary visible
and labelled as updating. Start with a configurable provider using local
Ollama. Generate in the parent's selected language (German or English).
On a language switch, reuse a matching summary or generate and cache it
on demand. Never show another language as the requested translation.

Start with observations from the first session and something specific to
celebrate. As evidence grows, cover strengths, difficult operations, recurring
errors and possible reasons, improvement or decline, frequency, consistency,
time per exercise, time of day and mistakes towards the end of sessions.
Describe patterns without diagnosing causes such as fatigue. Let parents
expand each conclusion to see supporting counts, dates or comparisons.

### Progress API and data lifecycle

- `GET /api/v1/documents/practice-history?kid_id=<uuid>&recent=false` returns
  the child's sessions newest first by `(practice_date, sequence)`;
  `recent=true` limits it to four. `practice_date` is the original Berlin
  mission date. `sequence` is a positive, non-null, one-based position on
  that date: 1 is the daily mission, 2 and later are extras. Neither value
  changes on resume. Each session keeps its own ID, exercise results and coins.
- `GET /api/v1/documents/progress?kid_id=<uuid>&locale=de|en` requires a parent
  session, scopes results to that family's requested child, and returns
  `Cache-Control: no-store`. The server caches snapshots by latest eligible
  completed mission, locale and request-day Berlin calendar date. The
  observation window includes that day and the preceding 29 Berlin dates.
  A mission completed on the request's Berlin date can also supply live advice
  when its original practice date is outside that window. This does not add
  the old practice date to the observations or change the session's date.
  Completion ties use the later practice date and sequence. A snapshot
  excludes exercises from missions after its source in `(practice_date, sequence)`
  order; advice also excludes missions completed after its source mission.
- When practice completes, the worker refreshes the most recently requested
  locale (German if none). A read schedules the requested locale when its cache
  is missing. While pending, `updating` is `true` and the response shows the
  most recent saved, unexpired snapshot for that child in the same locale. Its
  `observations`, `through_mission_id`, `through_practice_date`, `through_sequence`, and `advice`
  all come from that snapshot. Without one, `observations` is `[]` and the
  other four fields are `null`. If there is no eligible practice, the same
  empty fields are returned with `updating: false`.
- `through_mission_id` identifies the completed mission in the returned
  snapshot. The dashboard reads results separately and compares
  `through_practice_date` first, then `through_sequence` on matching dates, to
  flag older evidence as soon as a newer result appears. The response's `tomorrow` is
  always the next Berlin date at request time, including on an empty response.
  The snapshot's `advice.target_date` is pinned to the day after the source
  mission's Berlin completion date. If the dates differ, the advice is shown as
  saved advice for its stated date, not tomorrow's plan.
- A non-null `advice` contains the deterministic evidence and either a plan
  or a reason for abstaining. Legacy snapshots and later request-day
  observations-only refreshes have `advice: null`. Changing locale can request
  observations, but cannot create advice for a newer date from an old
  completion. Legacy summaries are not backfilled with advice.
- Observations are typed evidence, not generated prose. The dashboard renders
  German or English templates. Comparisons name the topic (`topic_id`) and show
  the matched task band and first-try counts out of each sample size, with session
  counts. An increase in rate can occur even when the number of successes drops.
  For comparisons across sessions or session halves, the operation, topic,
  layout, number of operands and each operand's digit length must match.
  Addition, subtraction and multiplication also match whether carrying,
  borrowing or regrouping is needed; division matches whether there is a
  remainder and how many digits the quotient has. No comparison uses exercises
  missing those features. Each side needs at least ten such exercises across
  three sessions and a change of at least 20 percentage points in the first-try
  rate. Older column-addition exercises use the topic saved on their mission
  when the exercise does not carry its own topic.
- `GET /api/v1/documents/progress-archive?kid_id=<uuid>&locale=de|en&page=0`
  requires a parent session and filters by the signed-in family, requested
  child and selected locale. It is read-only: it does not queue work or call a
  model. It returns `Cache-Control: no-store` and only saved, unexpired snapshots.
  `page` is an integer from 0 to 1,000,000 (default 0); each page has up to 12
  `entries` and `has_older` reports whether there is another page. Entries
  contain `mission_id`, `day`, `created_at`, `observations`, and nullable
  `advice`. Ordering is descending creation time, snapshot day, mission
  completion time, practice date and sequence. Same-day snapshots stay
  individually reachable. A child outside the family and a page with no
  matching saved entries both return an empty list and `has_older: false`.
- Re-authenticated `POST /api/v1/data/export` includes all of the family's
  unexpired saved snapshots across locales in `progress`. Each includes
  `mission_id`, `locale`, `day`, `created_at`, `observations` and `advice`
  (including its target date and evidence, or `null`). Pending snapshots are
  excluded. Snapshots expire 720 hours after creation; the worker sweep
  deletes both saved and pending rows. Re-authenticated
  `POST /api/v1/data/delete` erases those rows with the family, including
  unexpired rows. Advice does not extend raw active-time retention.

## 4. Plan tomorrow and revisit advice · [#92](https://github.com/nonvisual/knowdom/issues/92)

Recommend more, less or the same practice time tomorrow. Give total minutes,
topics with time allocations, a suggested time of day when supported, and
the reasons. This is advice only. It never changes exercise selection,
grading or rewards. Preserve dated summaries so parents can revisit earlier
advice and see how it changed.

The [first-version rules](decisions/DEC-I92-practice-advice.md)
use a 30-day active-time baseline. A usual practice time describes an observed
habit. Each saved recommendation keeps its target date and evidence, follows
the summary’s expiry, export and erasure, and remains available in the language
in which the summary was saved. Earlier summaries remain readable without new
recommendations added to them.

### Coordinated release and rollback

The previous schema head is `0016_repeat_practice`; this release expects
`0017_practice_advice`. **These versions do not support a
mixed-version deployment.** The previous API reports `/ready` as HTTP 503
`migration_required` on the new schema, and the previous worker refuses to
start. Keeping `observations` as a JSON array preserves stored data, not
mixed-version readiness. The new frontend also requires fields and an archive
endpoint that the previous API does not provide.

1. Put the parent site and API ingress in maintenance before migrating. Stop
   serving the previous frontend app shell and drain the previous API and
   worker; already-open tabs must not reach a mismatched API during cutover.
   Take a database backup. Run `knowdom migrate upgrade` from the new
   release. Start its API and worker and deploy its matching frontend. Check
   `/ready`, worker startup, and a saved summary in a browser before reopening
   traffic.
2. To roll back, take the site and API ingress back into maintenance. Stop
   serving the new frontend app shell, and stop the new API and worker before
   downgrading. Run the following targeted downgrade from the **new**
   release against the intended database with its normal database
   configuration. Do not use `knowdom migrate downgrade`: it downgrades to
   base, not to the previous release.

   ```sh
   uv run --locked python - <<'PY'
   from alembic import command
   from app.config import database_url
   from app.migrations import migration_config
   from app.repositories.database import lock_migrations, make_engine

   engine = make_engine(database_url())
   with engine.begin() as connection:
       lock_migrations(connection)
       config = migration_config()
       config.attributes["connection"] = connection
       command.downgrade(config, "0016_repeat_practice")
   engine.dispose()
   PY
   ```

3. This removes saved advice, not observations or repeat-practice sessions. Restore the previous frontend
   entry page and its matching assets alongside the previous API and worker.
   Before reopening traffic, check `/ready`, worker startup, a saved dashboard
   in the restored frontend, and a re-authenticated export. Make sure the
   entry page no longer serves the replaced frontend from cache. After either
   cutover, parents who already had the dashboard open should reload it or
   close and reopen the tab to load the matching frontend. Sign in again if
   prompted. Re-upgrading will not restore the removed advice. If the
   migration lineage changes, rehearse against the actual preceding release.

To rehearse from a checkout containing `0017_practice_advice`, extract the
backend and frontend from the release actually deployed, without switching the
working tree. The commit below is a tested example, not a rollback target
for every deployment. Use the existing locked frontend dependencies and
Playwright Chromium installation:

```sh
scratch=$(mktemp -d "${TMPDIR:-/tmp}/knowdom-prior.XXXXXX")
git archive cba7578ceb62ff377318ba95d694ef06bb549f7bd91514d4ee6c7e32db6fab01 backend frontend |
  tar -xf - -C "$scratch"
ln -s "$PWD/frontend/node_modules" "$scratch/frontend/node_modules"
uv run --locked knowdom test-postgres --prior-release "$scratch"
```

The opt-in proof accepts prior source at `0016_repeat_practice`. It uses a
disposable Postgres instance and synthetic family, and starts the actual prior
and new API and worker using the same dependency lock.
It checks the prior release's readiness failure on the new schema, then
checks prior readiness, worker registration, saved observations and export
after the targeted downgrade. It also serves the restored prior frontend
locally and signs in and reloads the saved dashboard in Chromium. The
`F-003-rollback` browser proof writes evidence to
`frontend/test-results/F-003-rollback/`. This rehearsal does not exercise a
production cache or traffic switch.
Regular `knowdom test-postgres` still checks the migration and old storage
projections without requiring prior source.

## Boundaries

- Show only the signed-in family's data. Check both languages on phone and
  desktop, including reload, mixed outcomes and totals against saved attempts.
- Before collecting timing or storing summaries, settle retention, export and
  erasure. Before model integration, settle evidence thresholds and validation
  of parent-only generated content. F-032's weekly digest is separate.
- **Future, outside these stages:** compare confirmed schoolwork and in-app
  practice by operation. Show sample sizes and comparable tasks; a difference
  in accuracy alone cannot establish that practice caused an improvement.
