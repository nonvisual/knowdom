# Worksheet practice in the current app

Decisions [DEC-030, DEC-031, DEC-044 and DEC-045](09-decision-log.md), [#84](https://github.com/nonvisual/knowdom/issues/84) and [#88](https://github.com/nonvisual/knowdom/issues/88).

## Parent

1. Choose or photograph one identifier-free test page. Check the preview and
   approve it. The local worker reads attempted calculations, comparisons and
   neighbouring hundreds or thousands, including written answers and visible
   marks. It must not solve the problems or fill in a missing sign or neighbour.
2. Compare the rows with the paper. Exclude anything misread. The app skips
   unsupported or unreadable work and compares the two reads in task order.
   The printed task and written answer must agree. If the reads omit different
   rows with identical printed tasks, they can mistake one row for another.
   See [the decision to restore ordered reading](decisions/DEC-I152-revert-row-localization.md).
   If the app warns that some work may be missing, you can either take a new
   photo or confirm only the usable rows. Skipped rows never supply practice.
   There is no manual problem entry. A page needs at least one usable, included
   row. See [the readable-page confirmation decision](decisions/DEC-I152-confirm-readable-partial-pages.md).

    Inline addition can ask for the first addend (`□ + 16 = 50`), the second
    addend (`34 + □ = 50`), or the total (`34 + 16 = □`). For either missing
    addend, review shows the written answer separately and checks it against
    the printed numbers. If the two reads can identify the row but disagree
    about the blank position, review shows that row as skipped. New practice
    keeps the same blank position and uses the existing number input.

   For Grade 4 A9 comparisons on German worksheets, operands can be plain
   digits (`8764`) or use one thousands dot before exactly three digits
   (`8.764`, `10.000`), with no leading zero in the first group. The range is still
   0 to 10,000. Signed numbers, decimal commas, and malformed or ambiguous
   grouping such as `0.876`, `8.76` or `8 764` are not usable. Check the printed
   operands as well as the written sign.

   For neighbouring multiples, check the heading (hundreds or thousands), the
   printed target and the two written neighbours in their original left/right
   order. A swapped or otherwise wrong pair may be exactly what was written;
   exclude the row if the app misread it. An unclear step, a missing or
   unreadable field, or a target outside 1–9,999 is shown in review but cannot
   supply practice. Neighbouring tens are available in daily and extra rounds,
   but the reader does not extract them. You can still confirm the other usable rows.

   For [division by splitting](15-staged-answers.md), both reads must agree
   on the visibly linked original division, the two ordered partial divisions
   and all three written answers. A bare division or incidental handwritten
   working does not establish the method. Check the printed parts and the
   copied answers in the detailed review before confirming. Using the topics
   alone does not save the split.
3. Check mark conflicts. If `13 ÷ 3 = 4 R 1` is crossed out, the arithmetic
   is still right. If `47 + 28 = 65` is unmarked, it still counts as a mistake.
   The mark is evidence, not the verdict. Missing or unclear marks do not
   prevent practice when both reads agree on the task and written answer.
   If the reads disagree on the mark alone, the app shows that it is unclear
   instead of picking a mark. If the child wrote `8764 < 8647`,
   review shows the written `<` even if the teacher marked it correct. A
   model can misread a plausible answer or miss a mark, so check the digits,
   sign and visible mark against the paper before confirming.
4. Confirm once for this page. The photo and temporary draft are deleted.
   Upload another page if needed. Pages confirmed before the child starts
   are eligible for the next mission, even that day. The receipt's
   `next_practice_date` is the Berlin eligibility date, not a reservation
   or a promise to replace unfinished practice. A new page cannot alter
   an active mission, and a pending upload never blocks practice from history.

## Child

The kingdom shows both mission cards. A disabled card explains how to unlock
it. Before the first confirmation, both are disabled. Resume unfinished
practice first, even across midnight. After completing it, return to the
kingdom to choose again.
Fresh is available while confirmed pages are unpracticed. Reinforcement becomes
available once a worksheet has been used. Each set contains 12 different,
verified problems with new numbers and similar difficulty. Division keeps
exact division separate from division with a remainder. Grade 4 A9 practice
asks children to compare whole numbers from 0 to 10,000 using `<`, `=`, or
`>`. Signed comparisons are a separate future level.

Grade 4 A9 neighbour tasks ask for the closest multiple strictly below and
strictly above the target, with step 100 or 1,000. For example, the neighbouring
hundreds of 8,000 are 7,900 and 8,100: the target is never its own neighbour.
Targets are 1–9,999 and solutions are 0–10,000, including the endpoints where
appropriate. The child can fill either field first and submits both for one
verdict. A malformed or incomplete pair costs no try; a complete wrong pair
uses the normal retry and reveal flow.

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

An eligible split contributes one staged task. The other slots use confirmed
work when available, or ordinary division review labelled separately. If two
new worksheets contain only splits, the second waits for another fresh round.
When the linked round includes a staged task from that page, its parent result
shows the three entries and one outcome for that task.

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

Neighbour practice retains the requested step in task identity, skill evidence,
the saved task used for replay, and the parent’s history. Hundreds and thousands
share the existing A9 worksheet review bucket. In daily and extra rounds, tens,
hundreds and thousands are separate skills.

Under DEC-045, a legacy single-page pool with exercises proves that page
was used, but a multi-page pool does not prove which pages supplied exercises.
Ambiguous links do not count as worksheet results. Those pages keep new-page
priority until they actually supply an exercise. Older grants stay unchanged,
and an unfinished legacy mission can finish with its frozen exercises and
original reward policy.

For parent results and advice, see the [dashboard](18-parent-dashboard.md).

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

## Neighbour rollout and recovery (#155)

Use the [same-version deployment runbook](decisions/DEC-I152-client-rollout.md)
for the worker, API and web client. Pause upload, confirmation and practice
writes and drain or stop the old worker. Keep the queue, database and secrets.
Deploy the new API reader first, then the matching client and worker before
reopening traffic. Do not mix pre-#155 and #155 binaries.

Neighbour rows extend the existing `vision-extraction.v3` draft format without
a version bump. Pre-#155 binaries cannot read the new neighbour tags in
drafts, confirmed receipts or frozen tasks. If a neighbour write may have
occurred, pause writes and worker processing and fix forward on the same
database and queue. Keep readers for both old rows and neighbour tags,
including the versioned grading rule for frozen tasks. Do not purge, downgrade,
or rewrite persisted data to make older binaries usable.

Rehearse with synthetic data using `knowdom test-postgres` and
`knowdom e2e --flow F-002`. Reopen older arithmetic and comparison material.
Then open an unexpired persisted neighbour draft, confirm the included rows,
resume a frozen neighbour retry after restarting the API, and reopen the saved
result with both steps and the original submitted pair. Keep normal photo
retention and draft expiry in effect.

## Missing-addend stored format and rollout (#175)

Worksheet drafts (`vision-extraction.v3`), confirmed arithmetic items and frozen
exercise parameters all default to `blank_position: "result"` when the field is
absent. For a result blank, `operands` holds the printed inputs in their original
order: `[34, 16]` means `34 + 16 = □`. For either addend blank, the operands are
the **visible addend and printed total**, in that order: `[16, 50]` with
`"first_addend"` means `□ + 16 = 50`; `[34, 50]` with `"second_addend"` means
`34 + □ = 50`. The written answer is stored separately from both printed
numbers. In either layout the verifier subtracts the visible addend from the total.
When independent reads conflict only on the blank position and the row can be
identified conservatively, review shows it as skipped without a written answer.

The parent worksheet response adds `arithmetic_checks`, an array of review
checks for usable missing-addend rows (empty when none apply). Each check carries
the row's `ordinal`, integer `expected_answer`, and `verdict`. It is not part of
the persisted draft or receipt and is not included in the kid's practice prompt.

Apply the existing [same-version deployment and fix-forward runbook](decisions/DEC-I152-client-rollout.md)
to #175. Pause upload, confirmation and practice writes and drain or stop the old
worker. Keep the queue, database and secrets. Deploy and check the new API reader
first, then deploy the matching client and worker before reopening traffic. The
new readers accept older records, but immediate pre-#175 readers reject the extra
`blank_position` field in new drafts, receipts and frozen parameters. Readers that
know only the result and second-addend positions reject the new first-addend value.

If a new-format write occurred or cannot be ruled out, do not roll back binaries.
Pause writes and worker processing and fix forward on the same database and
queue, keeping both reader forms. Do not purge, downgrade or rewrite records to
make older binaries usable. Before reopening traffic, verify an older result-blank
receipt still opens, reopen unexpired drafts and confirmed receipts for both addend
positions, resume frozen missing-addend practice after an API restart, and reopen
the completed result. Topic totals still count these tasks as mental arithmetic,
but result-blank carry trends do not compare a printed addend with a printed total.
Normal draft expiry and photo retention still apply.
