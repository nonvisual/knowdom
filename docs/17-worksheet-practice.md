# From a worksheet to daily practice

Decisions [DEC-030, DEC-031, DEC-044 and DEC-045](09-decision-log.md), [#84](https://github.com/nonvisual/knowdom/issues/84) and [#88](https://github.com/nonvisual/knowdom/issues/88).

## Parent

1. Choose or photograph one identifier-free test page. Check the preview and
   approve it. The local worker reads attempted calculations, written answers
   and visible marks. It must not solve the problems or infer marks.
2. Compare the rows with the paper. Exclude anything misread. The app warns
   about missing work and skips unreadable or unsupported rows. There is no
   manual problem entry. A page needs at least one usable, included row.
3. Check mark conflicts. If `13 ÷ 3 = 4 R 1` is crossed out, the arithmetic
   is still right. If `47 + 28 = 65` is unmarked, it still counts as a mistake.
   The mark is evidence, not the verdict. A model can misread a plausible
   answer, so the parent must check the actual digits before confirming.
4. Confirm once for this page. The photo and temporary draft are deleted.
   Upload another page if needed. Pages confirmed before the child starts
   are eligible for the next mission, even that day. The receipt's
   `next_practice_date` is the Berlin eligibility date, not a reservation
   or a promise to replace unfinished practice. A new page cannot alter
   an active mission, and a pending upload never blocks practice from history.

## Child

Before the first confirmation, wait. Resume unfinished practice first, even
across midnight. After completing it, return to the kingdom to choose again.
Fresh is available while confirmed pages are unpracticed. Reinforcement becomes
available once a worksheet has been used. Each set contains 12 different,
verified problems with new numbers and similar difficulty. Division keeps
exact division separate from division with a remainder.

| Mission | New mistakes | New correct work | Used mistakes | Used correct work | Due review |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh | 5 | 3 | 2 | 0 | 2 |
| Reinforcement | 0 | 0 | 6 | 2 | 4 |

Fill empty slots from eligible worksheet material, favoring mistakes. Fresh
covers each of the oldest eight unpracticed pages before taking any additional
new pages into a later mission. Reinforcement draws only from proven previously
used pages, including when a due review needs a substitute worksheet source.
Each mission freezes the sources it actually uses.
See [DEC-I146](decisions/DEC-I146-mission-choice.md).

## What returns

Track each child's skill by topic and operation, separating exact division
from remainder work. One daily rating summarizes resolved problems: any
unresolved mistake after retry means Again; otherwise any retry means Hard;
otherwise Good. Replay those daily ratings with FSRS to find due skills.
Only the first mission started on a Europe/Berlin date contributes ratings,
even if finished later. A page is new in the first mission that uses it:
all-new pages earn 10 base coins, mixed pages earn 7 and review earns 5.
Perfect and one-mistake bonuses still apply. The 40-coin cap uses the Berlin
completion day; reaching it never stops practice. No model assigns a grade
or reward. The worksheet shows its latest linked completed result, while
practice history keeps each session and its own reward.

Under DEC-045, a legacy single-page pool with exercises proves that page
was used, but a multi-page pool does not prove which pages supplied exercises.
Ambiguous links do not count as worksheet results. Those pages keep new-page
priority until they actually supply an exercise. Older grants stay unchanged,
and an unfinished legacy mission can finish with its frozen exercises and
original reward policy.

For planned parent results and advice, see the [dashboard](18-parent-dashboard.md).

Drain old writers before upgrading to `0016_repeat_practice`. The migration
moves resolved work from unfinished legacy missions to their original Berlin
mission date. On affected skill/date keys it recomputes the worst rating and
its owning attempt, removing now-empty dates and retaining reviews earned by
completed legacy missions on their existing dates. Saved attempts and grants
do not change.

The schema can roll back before repeat practice is used. A marker on each
mission that was active on upgrade survives downgrade along with repaired
reviews. The old writer ignores the marker. On re-upgrade, any further reviews
from a marked mission are credited to its original Berlin date, even if it
finished under the old writer. Unrelated completed reviews stay on their
assigned dates. If a misplaced rating displaced legitimate work on another
date, the migration recovers the correct owner from the saved attempts.
After a repeat-practice start request, extra mission or new-policy grant,
downgrade refuses to discard repeat-practice history.

### Updating or rolling back local synthetic tablets

Before switching versions, pause practice on the paired tablets and record whether
an unfinished mission is visible. Serve the matching API and frontend from the
same checkout, then reload each open tablet page. For an installed tablet app,
close it and reopen it. Keep the synthetic database and tablet pairing so the
saved mission can resume. Check that the home shows the same unfinished mission
or the expected practice actions before starting any new work.

During an update, start the new API before opening the new frontend. An old open
tablet can still submit a start without a mission type. The API replays a known key
first, then resumes any active mission, then uses Fresh if available or Reinforcement
otherwise. The new frontend can resume an unfinished mission on the old API.
When that API omits mission choices, the tablet displays update and reload
instructions and offers no new mission.

For rollback, pause practice, restore the previous frontend and API together,
and reload or reopen every tablet before starting again. Verify resume with the
saved mission before using the previous version’s default practice action.
