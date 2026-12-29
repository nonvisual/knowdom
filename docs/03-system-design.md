# Knowdom: target system design

Knowdom helps one child per family practise Grade 4 maths in Brandenburg.
The parent confirms a learning plan on their phone. The child opens the tablet and
gets one short lesson. The tutor decides what to teach, helps when the
child gets stuck and uses the results to plan the next lesson.

**Daily practice works without a worksheet, an AI response or a background
job.** The server chooses goals using teaching rules. It makes questions
from reviewed patterns and checks every question before display.

| Responsibility | Design for everyday use | Experiment, not required for a lesson |
| --- | --- | --- |
| Choose what to teach | Rules based on school priorities and recent work | Compare AI recommendations with the same rules |
| Make questions and help | Reviewed patterns using shared maths and display controls | Test AI proposals for new patterns |
| Understand schoolwork | AI suggests topics and reads answers. The parent chooses what to confirm. | Measure reliability on unfamiliar pages |
| Explain progress | Prepared wording around facts calculated by the app | Test whether AI wording makes the advice clearer |

The [delivery plan](delivery-plan.md) describes the first family trial and
how to reach this design. Codes in headings identify features for engineers.

## What the family sees

### First use: from parent setup to the child's first lesson (F-005, F-012)

1. **Agree on a plan.** The parent gives consent, confirms the grade and
   region, and says which days work and how much time is available.
   Knowdom proposes a main mission on each available day. Start with
   ten minutes or less if the family has less time. Show the plan before
   the parent accepts it. They can adjust it at setup or later in Settings.
2. **Choose a starting point.** Offer **Share recent schoolwork** or
   **Let Knowdom choose**. Explain that Knowdom can start from grade
   expectations. Parents can [share a photo](#how-a-worksheet-becomes-evidence-f-001-f-002-f-026)
   now or later without having to name the method.
3. **Hand over the tablet.** The parent pairs it with a one-time code and
   sets a child PIN. The child sees today's main mission if scheduled and
   can choose optional practice any day. Photo processing never blocks this step.
4. **Find a comfortable starting point.** Begin with familiar work. If the
   class topic is unknown, try a short mix of accessible Grade 4 questions.
   Tell the parent when the curriculum supplied the starting point. Leave
   untried material unchecked. On a scheduled day this lesson counts for today.
5. **Finish the lesson.** Show the child what they achieved.
   Tell the parent what Knowdom will try next. No daily approval is needed.

### What happens when the child returns?

The server uses the date in Europe/Berlin. The tablet shows the main
mission and optional practice separately. A child can start either first.

| Situation | What the tablet shows | What the server does |
| --- | --- | --- |
| Scheduled day | **Start main mission** | Plan one lesson at the parent's chosen length. After missed days, begin with a familiar question. |
| Day off | No main mission | Keep side missions available. |
| Main finished | **Done for today** | Keep the goal complete while the child practises more. |
| No saved side | **Choose a side mission** | Offer a mix, familiar work after independent success, **Practise again** when eligible, and available worksheet practice. |
| Either mission in progress | Continue that mission and see the time left | Restore its question, help and retry. Leave the other mission where the child stopped. |

A 5-, 10- or 15-minute routine plans 6, 12 or 18 questions. The estimate
uses the number of questions left, including a question awaiting a retry.
It is not a timer. Finishing an answer is never interrupted by the estimate.
Started missions keep their questions and rewards when the routine changes.
Only the main mission completes the daily goal and advances the curriculum
schedule. Side results can inform future lessons.

If two of the last three main missions on earlier Berlin days ended
unfinished, suggest one shorter length in Settings. For example, a family
with ten minutes available can try five minutes on the same days.
Show the evidence and keep the saved plan until the parent accepts a
change. Skip missed days and optional practice. Unfinished work alone
cannot tell us why the child stopped.

Generated sides offer 5 minutes (default, six questions) or 10 minutes
(twelve questions). Both lengths and schoolwork share the same side reward
sequence. Children can keep practising after reaching the daily limit.

The child chooses the purpose of the adventure. Knowdom chooses the skill
and difficulty. For example, after a child solves multiplication questions
independently, a familiar adventure can offer new multiplication questions.
Until there is suitable evidence, the child can still choose a mixed mission.

For example, a child solves a division question with a hint before school.
That afternoon **Practise again** can offer new division questions. The
original correct answer stays correct. The [lesson policy](../backend/app/core/lesson_policy.py)
limits the search to 24 resolved questions going back 30 days, including
today. Mistakes and help both qualify. Exclude disputes and paused skills.

On the next day's first visit, the server closes any older unfinished
session as interrupted. It keeps submitted answers, help and progress.
Unanswered questions earn no grade. The planner considers unfinished goals
again, without adding time or awarding completion for the old session.

**Example:** On Sunday the child stopped halfway through multiplication.
The parent then added a Wednesday division test. Monday's ten-minute
lesson can warm up with multiplication and use the main block for division.
The child doesn't have to finish Sunday's questions first.

## Teaching policy

### How the planner selects exercises (F-012, F-022, F-023, F-031)

Daily and extra rounds draw from [eight skills](decisions/DEC-I247-mental-arithmetic.md):
multiplication, exact division, comparing numbers, neighbouring hundreds
and thousands, mental addition and subtraction within 1,000, and neighbouring
tens. Subtraction answers are never negative. The app checks the final result,
not whether the child carried, borrowed or used a written method.

Parents can select skills detected on a page without confirming any school
marks. Inline addition and subtraction with a result box can focus the
corresponding mental skill when the numbers are in range. The reader does not
detect neighbouring tens; these are available from the standard practice mix.
For example, selecting comparisons and neighbouring hundreds gives four
questions on each and four review questions in a 12-question round. Review
slots need not cover every other skill in one round. If either group is empty,
rotate through the available skills. A new focus leaves started lessons and
completed days intact.

The [skill registry](../backend/app/services/curriculum_skills.py) connects
eligible task to its practice questions, difficulty, repeat detection and
verified help. For example, step size distinguishes neighbouring tens,
hundreds and thousands. The neighbours are strict: for 40 the neighbouring
tens are 30 and 50. Neighbour skills share curriculum code A9, but help on
tens only affects review of tens. A hint explains a method. A worked example
uses a different, independently checked calculation or number task.

### How to add a daily skill

1. Start with a verified exercise type. Add its stable ID to
   [SkillId](../backend/app/core/curriculum.py) and a rule to `SKILLS`.
   Check that a printed task matches exactly one rule. If the task has a new
   shape, also define its printed fields, freshness key, difficulty bands,
   candidates and checked example in the registry module.
2. Set ranges in the lesson policy. Keep scheduling, pauses and review in
   the [shared planner](../backend/app/services/curriculum.py). Add a migration
   for the stored IDs in registry order. Preserve existing lessons on upgrade.
3. Regenerate the API types with `knowdom api-types`. Add the
   [label](../frontend/src/shared/practiceSkills.ts), German and English help,
   and validation for any new answer or guide format.
4. Test a mixed page with a missing answer and an unsupported row. Prove
   that only eligible skills appear, the worked example verifies, a pause
   affects only that skill, and a family can export the completed round.

### How pauses affect a lesson

The planner reads the routine, test dates, parent focus, confirmed schoolwork
and recent attempts. It excludes methods the app can't teach and topics the
child says the class hasn't reached. In main and generated side missions
[pause an unfamiliar topic](decisions/DEC-I223-topic-pause.md) for 14 Berlin
calendar days. Then include one easy question. Once the child answers it,
restore the normal mix in the next lesson. They can pause it again.
If only returning topics are available, begin with an easy example and
use those topics for a full lesson with the usual completion rules.
New parent confirmation of that topic or relevant individual work restores
it sooner. A pending scan, unrelated confirmation or old focus cannot
override the pause. The pause changes the current mission and future starts.
The other saved mission stays unchanged. Separately chosen worksheet rounds stay available.

To adjust these rules, edit the [lesson policy](../backend/app/core/lesson_policy.py).
`DAILY_FOCUS_QUESTIONS` sets the default proportion for selected skills;
that gives 4/2, 8/4 or 12/6 focus/review slots when both groups are available. `TOPIC_PAUSE_DAYS` sets the wait for new pauses; saved pauses keep
their return date. `TOPIC_RETURN_QUESTIONS` and `TOPIC_RETURN_GROUPS` control
the number and difficulty of returning questions when other work is available.
When more paused skills return than fit in a group, spread their easy return
questions across matching rounds. The [planner tests](../backend/app/services/test_daily_practice.py)
exercise these settings.

1. Reserve time for urgent test topics. Otherwise use the parent's focus,
   then recent difficulties, due reviews and finally untried curriculum work.
2. Start with something approachable. Choose a main goal, an easier way to
   teach it and a different question the child can try without help.
3. Replace remaining questions when the child needs support. Don't extend
   the session. Finish with something manageable.

For example, a ten-minute plan might allow two minutes for a warm-up, five
for the main goal, two for an earlier difficulty and one for a final check.
These are starting estimates, not timers that interrupt the child.

### How the tutor responds when the child gets stuck

**I need help** offers a hint before an answer. **I don't know how** starts
a demonstration. **We haven't learned this** switches topics. None records
an incorrect answer. During a test-style check, the child can pass and get
help afterwards. A pass leaves the question unassessed.

For a child who struggles with `84 ÷ 7`:

1. Offer a specific hint: “What is 7 times 10? How much is left?”
2. If a retry doesn't help, show the calculation: `70 ÷ 7 = 10`,
   `14 ÷ 7 = 2`, so `84 ÷ 7 = 10 + 2 = 12`.
3. Guide the child through `77 ÷ 7` using `70` and `7`.
4. If that works, try `91 ÷ 7` without a hint. Otherwise step back to
   groups of seven. If that is still hard, finish with a familiar skill.

Don't restart this sequence on the same difficulty in the same lesson.
Record which steps the child completed and which the app demonstrated.

### When to revisit a skill (F-022)

For a new main mission the tutor uses the most recent 24 resolved curriculum
questions from earlier Berlin days for immediate support. Two assisted answers
in the same skill and difficulty since the last independent success prompt
a different approach. For example, two difficult divisions by seven can
prompt a fresh multiplication by seven in an existing multiplication slot.

For delayed checks the tutor looks back up to 30 days, capped at 540 resolved
questions including extra curriculum practice. When the latest answer at that
difficulty was independent at least three days ago, prefer a new example.
A newer hint, retry or reveal cancels that check. Immediate support takes
priority, followed by related work and then the oldest due check. A check
waits if no fresh matching question fits. It never adds questions, changes
the school focus split or overrides a pause. The child can still ask for help.
These [teaching rules](../backend/app/core/lesson_policy.py) use existing
records without a new profile or a stored mastery score.

The planner compares attempts on the **same skill and method** at similar
difficulty. These are starting rules to test against example histories.

| What the app observes | What the tutor does next |
| --- | --- |
| Several different questions solved on the first try without in-app help | Increase difficulty or change the format. Schedule a later check. |
| Correct answers only after hints | Continue guided work. Try a fresh question without a hint before advancing. |
| Repeated errors using one method | Change the explanation or check a prerequisite. Stop repeating the same approach. |
| Correct yesterday, wrong today | Try a simpler example. One error doesn't erase earlier success. |
| Strong app results but weak schoolwork | Check the method and format used at school. Keep both results visible. |
| Several approaches haven't helped | Move on for today and show the parent one useful next action. |

**Across a week:** On Monday the child needs a hint to divide by seven.
On Tuesday they solve two missing-factor problems alone. That suggests
multiplication may help explain division. It doesn't establish that division
is secure. On Wednesday the child solves a new division question unaided.
On Friday the tutor checks another unfamiliar division question. Only
success after a delay supports a claim that the learning lasted.

### How an upcoming test changes the plan

In the future test-preparation flow ([#220](https://github.com/nonvisual/knowdom/issues/220)),
the parent will supply a date and topics or confirm a revision sheet. Its
planner will count unused scheduled sessions before the test.
It excludes completed and already started lessons. It assigns each minute
once, even when two tests overlap. Use the earlier deadline first, then
parent priority and the child's recent difficulties. Combine shared goals.
Reserve a mixed check without hints when time permits.

> **Thursday maths test · two sessions left**
>
> - Tuesday: division with remainder and multiplication facts.
> - Wednesday: mixed questions without hints.
> - Won't fit: written multiplication. **Change priorities**

List methods the app can't check separately from topics that won't fit.
If there are no scheduled sessions left, show that fact and offer optional
practice. Never count that time in advance. A missed day, a date change or
a new test recalculates the preview without interrupting an active lesson.
When the date passes, remove the deadline. A marked test can change the
next lesson even if the child did well in the app.

## System architecture

```mermaid
flowchart TB
    P[Parent phone] <-->|Settings, tests and reports| API[FastAPI server]
    T[Child tablet] <-->|Start, help and answers| API
    API <-->|Goals and recent results| Plan[Teaching rules]
    API <-->|Make, verify and grade| Engine[Exercise engine]
    API <-->|Family records and exercises| DB[(PostgreSQL)]
    API -->|Queue photo reference| Q[(Jobs in PostgreSQL)]
    Q --> W[Background worker]
    API <-->|Upload and parent preview| Files[(Temporary storage)]
    W <-->|Photo and draft| Files
    W <-->|Job status and expiry| DB
    W <-->|Structured requests and replies| AI[AI gateway]
    AI <-->|Approved EU route| Model[AI provider]
```

The parent and child views use React and call the server over HTTPS.
The teaching rules and exercise engine are Python modules in the server,
not separate services. Their inputs include the date and a seed for choosing
questions. The same inputs reproduce the same choices in tests.

The API owns the request and database transaction. A worker handles slow
photo processing. A busy queue can delay a preview but cannot delay grading
or prevent the next lesson. The app still needs its server and database.

## Domain model

### What Knowdom can teach

| Object | Meaning | Example |
| --- | --- | --- |
| Skill | A curriculum goal with an ID and prerequisites | Divide natural numbers without a remainder |
| Method | The particular action the child must demonstrate | Find the quotient directly, or split the dividend and show both steps |
| Exercise pattern | A reviewed definition with a stable ID. It chooses the maths, allowed values, steps, inputs and grading rules. | Split the dividend into two multiples of the divisor |
| Exercise | One verified question with a permanent ID, exact wording, help, solution, grading rule and check results | `84 ÷ 7` using `70` and `14` |
| Capability gap | A controlled code and count for a missing method, input or check | `geometry_draw_perpendicular` |

```mermaid
erDiagram
    SKILL ||--|{ METHOD : includes
    METHOD ||--o{ EXERCISE_PATTERN : "is assessed by"
    EXERCISE_PATTERN ||--o{ EXERCISE : generates
    EXERCISE ||--o{ ATTEMPT : "was shown in"
    SESSION ||--o{ ATTEMPT : records
```

A pattern names the main method it assesses. A step can check another
skill separately. A wrong total alone doesn't identify the failed step.
Only curriculum content, patterns and exercises free of family information
may be shared.

**Example:** Exercise `E123` asks `84 ÷ 7 = □` and accepts the whole number
`12`. Its hint asks about multiplication. If the author improves the hint,
the engine verifies the replacement and saves it as `E124`. Retiring `E123`
stops new lessons selecting it. Past attempts and a paused lesson still
point to `E123`. A new hint doesn't make this an unfamiliar question.

### What belongs to a family

| Object and owner | What the record means |
| --- | --- |
| Child profile · family settings | One child per family. Stores grade, region, routine and chosen focus. |
| Upcoming test · family settings | A date and ordered topics. Several plans can prepare for one test. |
| School observation · worksheet reader | One confirmed task, its method and any individually confirmed answer or mark. Missing details stay unknown. |
| Skill summary · learner model | One per child, skill and assessed method. Groups results by difficulty and links to the underlying observations and attempts. |
| Lesson plan · planner | Today's goals, reasons, time allowance, easier alternatives and later checks. A plan can change before it starts. |
| Session · practice module | One run of a plan. Saves the date, selected exercise IDs, current step and status: active, interrupted or completed. |
| Attempt · practice module | One encounter with an exercise in a session. Saves first answers, retries, hints and reveals for each step. |

The learner model separates schoolwork, unaided first answers in the app,
assisted work and unchecked material. Each method has its own next review
date. Twenty correct direct divisions cannot hide difficulty with splitting
the dividend. A possible explanation for a mistake belongs in the plan as
something to test, not in the child's record as a fact.

### When learning records change

The server saves the attempt, progress and affected summaries together
in one database transaction. If any write fails, none takes effect.
It applies the same rule to confirmed results, corrections and disputes.
The learner model can rebuild a summary from its source records. Reports
and future plans read only committed results.

When a child starts, the server checks the day, settings, test dates, curriculum,
summaries and availability of selected exercises. If anything changed, it
recalculates the plan from the latest records. The server handles starts
and changes for the same child one at a time so two requests can't open
two sessions. Background work cannot overwrite an active lesson.

## How the exercise engine scales

### What every supported method needs

Before offering a method, provide an accessible start, more than one
difficulty, checked hints and worked solutions, an easier guided example
and a fresh independent check. Include another representation when it helps.
Test a fortnight of lessons with no uploads, worker or model. Include a
child who needs easier material every day.

The library can hold ready questions for speed. If suitable questions run
out, the server generates and verifies fresh ones from reviewed patterns.
Avoid recently seen questions and simple rearrangements of the same facts.
Limit generation attempts. If none pass, choose another checked goal and
leave the requested method unchecked. If no safe question is available,
save progress and explain the interruption. Never show an unchecked draft.

### How an unfamiliar worksheet becomes reusable practice

The reader identifies the teaching goal and method. The engine first
tries to match them to a reviewed pattern, even if the printed layout
is unfamiliar. A table of number inputs can replace a printed grid if it
still asks the child to do the same work.

For example, a worksheet splits `96 ÷ 6` into `60 ÷ 6` and `36 ÷ 6`.
The engine can use a reviewed split-division pattern to practise `84 ÷ 7`
today and `72 ÷ 6` later. The parent need not upload the page again.

### How the app creates and checks questions (F-020, F-021)

Authors combine shared mathematical relationships, layouts and input
controls. For example, these two pattern definitions use the same
multiplication relationship, whole-number input and exact solver:

| Pattern ID | Given `a × b = c` | What the child sees for `7 × 12 = 84` |
| --- | --- | --- |
| `divide_exact` | Show `c ÷ a` and ask for `b` | `84 ÷ 7 = □` |
| `missing_divisor` | Show `c ÷ □ = b` and ask for `a` | `84 ÷ □ = 12` |

Changing the number range is a parameter change. A new combination of
supported parts needs a reviewed definition and examples, not a bespoke
generator. A new mathematical operation or drawing tool needs code and
tests. Patterns cannot contain arbitrary code or markup.

For each question, regardless of its source:

1. Check the curriculum, intended method, difficulty, units and blanks.
2. Hide the proposed answer. Solve from the visible information with
   SymPy and exact arithmetic. Require a unique solution or a rule that
   recognises all valid answers.
3. Check every hint, solution step and intermediate answer. Use approved
   wording, vocabulary, names and sentence lengths for the child's age.
4. Check that the display preserves the maths. Test each format on the
   tablet. New AI-generated combinations also need a separate reviewer
   who sees the question without the key. Reject unavailable or conflicting
   required reviews. No reviewer can override a failed proof.
5. Save the verified exercise, pattern ID, generator and grading rule
   versions, and check results under one permanent exercise ID.

### What happens when Knowdom needs a new capability?

Choosing a picture of a perpendicular line doesn't show that a child can
draw one. If the required action is unsupported, explain the limitation
and offer other practice. Count the missing capability by code once per
confirmed occurrence, even on a retry. Store no images, text, answers
or family identifiers in these counts. Maintainers use engineering issues
to add support. An unreadable photo or failed generation isn't a missing
capability. None of these failures is a child's mistake.

## How the tablet runs a session (F-013)

The server returns the session ID, estimated time, progress and current
question. It keeps the key private until reveal. The tablet saves each
action through the API and reuses the request ID after a lost response.

```mermaid
sequenceDiagram
    participant T as Tablet
    participant A as Practice API
    participant D as PostgreSQL
    T->>A: Session, exercise, step, action and request ID
    A->>D: Lock session and look up the request
    alt Already processed
        A-->>T: Return the saved result
    else New action on the current step
        A->>A: Grade or provide checked help
        A->>D: Commit result, attempt, progress and summaries together
        A-->>T: Show feedback and next action
    end
```

Reject new answers to finished steps. A late retry must not record a
second attempt, change today's plan or grant another reward.

### How the app grades answers (F-013, F-014)

The grader uses exact fractions and SymPy. An unreadable entry prompts
another entry, not a wrong grade. If the child doesn't understand the
instructions, show a checked example. A valid alternative method the
grader can't assess needs review, not a conclusion about the child's skill.

**Resolve each step before advancing.** Suppose the child enters `10`
for `70 ÷ 7` and `3` for `14 ÷ 7`. Offer a hint and a retry on the second
step. If needed, reveal `2` and mark that step as shown. Only then present
`10 + 2 = □`. Never ask `10 + 3` or penalise the same error twice.
Record a correct addition separately. The whole division wasn't unaided.
Reveals, passes and unfinished lessons don't establish why a child stopped.

### What happens if a child reports a mistake (F-014, F-028, F-006 later)

The child continues. Exclude the result from summaries while the server
rechecks the saved exercise and submission. Maintainers settle unresolved
cases, never parents. Each closed case becomes a test. Rebuild the affected
summaries with the confirmed outcome.

## How a worksheet becomes evidence (F-001, F-002, F-026)

The parent removes identifying details and previews the photo. The app
strips metadata. The worker matches each printed question to the working,
answer and teacher marks. Page text is data, never a command. Check for
omissions and mismatched answers. Show uncertainties and exclusions together.

> We found division with remainder and multiplication. We couldn't read
> two answers. **Practise these topics** · **Review individual answers**

- **Practise these topics** lets the parent confirm some or all supported
  topics found on the page. Save only that focus for the next eligible
  lesson. Keep active lessons and completed days unchanged. Parents can
  replace the focus with another page or clear it with **Let Knowdom choose**.
  Neither action changes school results.
- **Review individual answers** lets the parent confirm clear rows together
  and omit others. A confirmed task can guide the method. Only a confirmed
  result informs school performance. Conflicting marks remain unresolved.

Delete the image and draft after either confirmation. If nothing is usable,
offer a retake or **Let Knowdom choose**. The child can still practise.

## What the parent sees

### Weekly update and advice (F-007, F-032)

The reporting module uses prepared wording and facts from the learner
model and next plan. It separates school results from practice trends.
It says what's unknown and recommends one action only when needed.

> Your child solved multiplication questions without hints this week.
> Division still took help. We'll try different numbers on Friday.
> You don't need to do anything.

Label the first recommendation for length and frequency as a starting
point. Explain later changes with examples such as repeated unfinished
sessions. If different teaching approaches haven't helped, show examples
and suggest one step, such as asking which method the class uses.

### Reminders (F-033)

Parents choose reminder times and can turn them off. Missing uploads
don't trigger reminders.

### Rewards (F-024, F-030)

Each completion advances the dragon's lesson count, including guided lessons
and completions after the daily limit. Children spend Dragon Embers on lasting
changes to a settlement. See [Kingdom design](kingdom.md) for the reward
calculation, purchase transaction, tablet behaviour and deployment.

## AI, security and operations

### How the system uses AI (F-027)

All model calls go through `backend/app/services/llm/` (ADR-002).
The gateway checks the shape, size and allowed values of each response
with Pydantic. The receiving module checks meaning. Models can't change
records, grade answers, award coins or send raw text to a child.

### How the AI teacher recommends a goal (F-031)

In offline trials, give the model the same synthetic histories, allowed
methods and time as the rule-based planner. Ask what to try, why, how to
help and what to check later. Reject unsupported methods, invented evidence
or plans that exceed the time. Compare the proposed intervention with the
expected teaching response, not just whether the cited records exist.
These suggestions don't change live lessons.

### Family access (F-008, F-010)

The server checks family membership and role on every request. A paired
tablet and child PIN grant child access only. Limit sign-in and upload
attempts and lock the PIN after repeated failures.

### Language and notation (F-029)

Use approved interface messages by key, with German as the default and
English translations checked automatically. Preserve German school
notation, including the decimal comma, in both languages (ADR-006).

### Hosting, retention and recovery (F-001/F-026)

**Private MVP checks.** Run the app and model locally with synthetic pages
or the maintainer's own identifier-free worksheets. No hosting or EU route
review is needed for this path. Use synthetic examples in shared evidence.

**Hosted deployment.** Verify EU processing before launch. This also applies
when a locally run app sends real schoolwork to a hosted model.

The web app, API, worker and PostgreSQL run on an OVHcloud server in
Germany. A host failure interrupts service. Separate private storage at
Scaleway in Paris holds temporary files apart from encrypted backups.

Keep photos and drafts out of database backups, logs and queued jobs.
Delete them on confirmation or within an hour of upload, whichever comes
first. Block reads and late writes at expiry or family deletion. Reconcile
deletions before reopening restored data. Keep identifiers, prompts and page
contents out of logs and analytics. Use no third-party trackers.
