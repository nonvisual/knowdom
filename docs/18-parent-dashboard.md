# Parent dashboard · F-003

[Decision DEC-033](09-decision-log.md#dec-033--give-parents-session-results-and-progress-advice) · [Plan #86](https://github.com/nonvisual/knowdom/issues/86).
These are planned stages. Parents should quickly see how practice went,
what deserves praise and how to help tomorrow.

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
by operation. Count each resolved exercise once: **first try**, **correct
after retry** or **answer revealed**. Summarize which operations needed help.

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
  session, is family-scoped, and returns `Cache-Control: no-store`. The server
  caches snapshots by latest completed mission, locale and Berlin calendar
  day; the browser must not HTTP-cache them. The 30-day observation window includes
  that day and the preceding 29 Berlin dates.
- When practice completes, the worker refreshes the most recently requested
  locale (German if none). A read schedules the requested locale when its cache
  is missing. While pending, `updating` is `true` and `observations` contains the
  last available snapshot in that same locale, or `[]`. No eligible practice
  returns `updating: false` and `observations: []`. The open dashboard reads
  new saved results separately and does not wait for the worker before showing them.
  `through_practice_date` and `through_sequence` identify the last session
  included in the returned snapshot (including when that snapshot is older
  than the current results). Both are `null` without a snapshot.
  Compare the date first, then the sequence on matching dates, to label
  older evidence as updating as soon as a newer completed session appears.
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
- Re-authenticated `POST /api/v1/data/export` includes the family's unexpired
  saved snapshots in `progress`, with mission ID, locale, day, creation time
  and evidence. It does not include pending work. At 30 days (720 hours) from
  creation snapshots expire, and the worker sweep deletes both saved and pending
  rows. Re-authenticated `POST /api/v1/data/delete` deletes those rows with the
  family, including unexpired rows.

## 4. Plan tomorrow and revisit advice · [#92](https://github.com/nonvisual/knowdom/issues/92)

Recommend more, less or the same practice time tomorrow. Give total minutes,
topics with time allocations, a suggested time of day when supported, and
the reasons. This is advice only. It never changes exercise selection,
grading or rewards. Preserve dated summaries so parents can revisit earlier
advice and see how it changed.

The [first-version rules](09-decision-log.md#dec-045--suggest-tomorrows-practice-from-saved-evidence)
use a 30-day active-time baseline. A usual practice time describes an observed
habit. Each saved recommendation keeps its target date and evidence, follows
the summary’s expiry, export and erasure, and remains available in the language
in which the summary was saved. Earlier summaries remain readable without new
recommendations added to them.

## Boundaries

- Show only the signed-in family's data. Check both languages on phone and
  desktop, including reload, mixed outcomes and totals against saved attempts.
- Before collecting timing or storing summaries, settle retention, export and
  erasure. Before model integration, settle evidence thresholds and validation
  of parent-only generated content. F-032's weekly digest is separate.
- **Future, outside these stages:** compare confirmed schoolwork and in-app
  practice by operation. Show sample sizes and comparable tasks; a difference
  in accuracy alone cannot establish that practice caused an improvement.
