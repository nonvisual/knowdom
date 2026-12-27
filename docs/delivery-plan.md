# Delivering Knowdom one family outcome at a time

**Can a child return tomorrow, start and finish a useful lesson without an
adult running it?** Test this before expanding the exercise library. The
[system design](03-system-design.md) describes the destination. All five
[family stories](06-mvp-scope.md) remain in scope.

Start immediately with synthetic examples or your own identifier-free
worksheets on your machine. [Private MVP checks](verification/pilot.md#private-mvp-checks)
don't depend on hosted rollout. Use synthetic data for shared evidence
and AI comparisons. Complete the pilot checklist before hosting for families
or inviting other families.

## 1. Let a child practise independently

The [tablet](04-statecharts.md#1-kid-mission-loop-f-010-f-011-f-012-f-013-f-014-f-015)
can start daily multiplication and exact division without a worksheet.
Keep that path available while adding optional schoolwork at setup.

1. **Define the rules first.** Update the statecharts for starting without
   a photo, asking for help, pausing and returning on a later day. Revise
   the [formal model](../specs/README.md) and its tests in a human-reviewed
   verification change. Prove that grade-based practice can start and that
   unconfirmed work cannot influence a lesson, assessment or reward. Retain
   the review, expiry, deletion and ledger guarantees.
2. **Prepare a small teaching set.** Start with related multiplication and
   division skills. Review the methods against the [Brandenburg curriculum](13-brandenburg-grade-4-mathematics.md).
   Use the arithmetic solver, input controls and exact grader. Add one
   related pattern by configuration alone. Check the [minimum teaching materials](03-system-design.md#what-every-supported-method-needs)
   before offering each method.
3. **Connect one complete journey.** Keep account setup, consent, PIN and
   pairing. Let the planner accept a curriculum goal without a photo or
   invented worksheet. Replace the child's
   choice of worksheet modes with one daily action. Keep confirmed
   schoolwork available as optional context.
4. **Finish the loop.** Add help before submission, guided recovery,
   same-day resume, visible kingdom progress and a short parent result.
   Preserve exercise IDs, past attempts and rewards. For a lesson already
   in progress, use the saved work and apply the new day rule on return.
   Never repay a grant or count unfinished work as completion.

**Before expanding:** simulate 14 days without uploads, AI or a worker.
Start with no ready questions. Test repeated difficulty, an interrupted
step, simultaneous starts, a lost response and a date change. Verify that
fresh checked questions remain available, retries don't duplicate work
and the parent can see what happened.

## 2. Adapt the next lesson

Alongside adaptation, prioritise [topic confirmation](https://github.com/nonvisual/knowdom/issues/224)
for the next round of discovery. At setup and later, let parents share a
page or let Knowdom choose. Reuse the same upload for topic confirmation
and detailed review. [Defer manual topic entry](decisions/DEC-I224-schoolwork-first.md).

Record independent, assisted and revealed steps separately. Update each
affected skill and method with the attempt. Test the [teaching rules](03-system-design.md#when-to-revisit-a-skill-f-022)
against scripted histories. Start another session immediately after a
correction or dispute and check that it uses the corrected evidence.

**Evidence:** a child who solves direct division but struggles to split a
dividend gets help with splitting. Later, check a different problem without
hints. The weekly report distinguishes the two methods and explains any
change to the suggested routine.

## 3. Prepare for a school test

Add editable dates and topics, a preview of remaining sessions and a mixed
check. Test overlapping deadlines, a missed day, a moved date, too many
topics and a test added during or after today's lesson.

**Evidence:** the preview fits the available time, names omitted methods
and respects completed work. Ask whether the parent spent less time planning.
Compare later marked work with the methods practised. When results disagree,
check the school's format in the next lesson.

## 4. Make schoolwork worth the parent's time

Build on **Practise these topics** and detailed review. Match confirmed
examples to reviewed patterns and count missing capabilities by code.

**Evidence:** time active parent review separately from processing. Topic-only
confirmation must never become a school result. Use one mixed page to
produce two lessons with fresh questions and the same method. Unreadable
answers remain unknown.

## 5. Decide where additional AI helps

Run synthetic comparisons from the first stage. Consider live adoption only
after a separate review. Give the model and the baseline the same learner
histories, goals, time and supported methods. Include unfamiliar examples
and cases where a child needs a different teaching approach.

Compare planning decisions, exercise variety, correctness, preparation time
and cost. Count retries, rejected questions, reviewer calls and fallback
use. The [local trials](tutor-feasibility.md) tested transformations of
supplied facts, not reliable invention of new patterns. Prefer the simpler
approach unless the alternative shows a measurable benefit and passes all
publication checks. Automatic publication across families is not required.

## How to judge the first family trial

Before the trial, agree on the observation period, scheduled days and what
improvement would justify continuing. Record the family's usual routine
for comparison. A short weekly diary is enough. Don't infer adult help
from whether a child used a hint.

| Question | What to record | What would support continuing |
| --- | --- | --- |
| Does the child return? | Scheduled days, starts and parent-reported reminders | Repeated starts without reminders, including after a hard day |
| Can the child finish? | Starts, completions, adult help and sessions unfinished at day end | More lessons finished without coaching and fewer abandoned sessions |
| Does the difficulty fit? | Ask the child “Too easy, about right or too hard?” | The child can recover after a mistake without repeated frustration |
| Does the parent do less? | Weekly minutes preparing, reminding, supervising and reviewing work | Less total parent time than the previous routine |
| Does learning last? | Later unfamiliar questions on previously assisted methods | More correct first attempts without help after a delay |
| Does practice help at school? | Later comparable marked work, when available | Improvement on the practised method; differences prompt a follow-up check |
| Is delivery affordable and fast? | Time to first question and total running cost, including failures, per completed lesson that covered its goal | Practice starts without waiting for a model and the cost fits the agreed budget |

Review individual cases alongside counts. If the child still needs an adult
to start or repeatedly gets stuck, improve the daily experience before
expanding scope. Missing school results mean transfer is unknown.
