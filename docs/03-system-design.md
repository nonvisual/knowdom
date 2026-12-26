# Knowdom: target system design

**Status: proposed architecture.** Knowdom is a maths tutor for one child
per family in Grade 4 in Brandenburg. A parent sets a practice routine on
their phone. The child uses a tablet to practise independently. The tutor
chooses what to teach, prepares the child for school tests and tells the
parent when help would make a difference.

The design rests on three requirements:

- **Practice must work without schoolwork.** The curriculum supplies the
  starting point. The child's answers guide later lessons. A worksheet or
  marked test gives the tutor additional information about school.
- **The child must not have to wait for AI.** The system prepares lessons
  in advance. It can also build a lesson from a library of checked exercises.
- **The app must be able to justify each grade.** It solves every question
  independently of the AI that proposed it. It saves the exact question
  and grading rule so it can reproduce the result later.

The codes in parentheses identify features (`F`) and architecture decisions
(`ADR`) for readers who want to trace them to code and tests.

## First use: from parent setup to the child's first lesson (F-005, F-012)

The parent makes one choice about the first lesson: **Should Knowdom
start with a mix of Grade 4 questions or use recent schoolwork?** Either
way, the first lesson counts as today's practice.

1. **Parent: set up the family account.** On the phone, the parent gives
   consent, confirms Grade 4 in Brandenburg and accepts or changes the
   suggested practice days and session length.
2. **Parent: choose a starting point.** The app offers two options:
   - **Start with a short maths check.** Knowdom picks a few questions
     from different parts of the Grade 4 curriculum. The parent doesn't
     need to know what the class is studying. The app explains that these
     questions are based on the grade, not on the child's schoolwork.
   - **Use recent schoolwork.** The parent can photograph one or more
     marked tests or worksheets. For each page, the parent checks what
     Knowdom read and confirms the questions it can use. Knowdom chooses
     similar questions with different numbers. For example, if the child
     missed `96 ÷ 8` at school, the first lesson might include `84 ÷ 7`.
3. **Parent: hand over the tablet.** The parent pairs the tablet using a
   one-time code and sets a child PIN. The tablet shows **Start today**
   and how long the lesson should take. The parent can leave at this point.
4. **Child: try the first lesson.** The lesson starts with an approachable
   question. The child can ask for a hint, try again or see a solution.
   Knowdom records which questions the child solved alone. If interrupted,
   the child can continue where they stopped.
5. **Knowdom: explain what happens next.** The child sees what they
   accomplished and that they're done for today. The parent sees what
   Knowdom learned and what it will try next. For example: “Your child
   solved two multiplication questions alone. Division took a hint.
   Tomorrow we'll try division with different numbers.” Skills the child
   hasn't tried remain unchecked. The first lesson doesn't produce a grade.

**If a photo isn't ready:** The parent can choose **Start with a short
maths check** at any time, including when a page is unreadable. The planner
uses only schoolwork confirmed before the lesson starts. A page confirmed
later informs the next lesson without interrupting the child. The family
can also add schoolwork after setup.

## System architecture

Knowdom has one web application with separate parent and child views.
Two Python processes serve it. The API handles requests that need an
immediate answer. A background worker handles slower tasks such as reading
photos, planning lessons and checking new exercises.

```mermaid
flowchart TB
    P[Parent on phone] -->|Setup, schoolwork, tests| Web
    C[Child on tablet] -->|Practice and help| Web
    subgraph Knowdom
        Web[React web app] <-->|HTTPS and JSON| API[FastAPI server]
        API <-->|Family records, lessons and attempts| DB[(PostgreSQL)]
        API -->|Queue work| Q[(Job queue in PostgreSQL)]
        Q -->|Job ID and record references| W[Background worker]
        W <-->|Read evidence and save checked results| DB
        API <-->|Upload and parent preview| Temp[(Temporary file storage)]
        W <-->|Read photos and save drafts| Temp
        W <-->|Structured requests and replies| AI[AI gateway]
    end
    AI <-->|Approved EU processing route| Model[AI provider]
```

The API and worker share a codebase and database. This lets the server save
an answer and queue the work it triggers in one database transaction. A
slow model call occupies the worker, not a child's request. The trade-off
is that a backlog can delay personalised lessons and worksheet previews.

### Responsibilities and interfaces

The API and worker call the same software modules. Each module controls
changes to the records it owns. For example, the lesson planner can ask for
a child's skill summary, but only the learner model can update it.

| Module | What it receives | What it owns and returns |
| --- | --- | --- |
| Family settings | Consent, grade, routine, chosen topics and test dates | The child's settings and the parent's latest instructions |
| Curriculum | Grade, region and skill | Skills, the order in which they build on each other, and the methods allowed for each skill |
| Worksheet reader | A temporary photo and the parent's confirmation | A draft for review, then confirmed school observations |
| Learner model | School observations and graded attempts | A summary for each skill, with links to the work behind it |
| Lesson planner | Skill summaries, curriculum, parent instructions and available time | An ordered lesson plan and the reason for each choice |
| Exercise library | A request for a skill, method, difficulty and question format | Checked questions, hints, worked solutions and grading rules |
| Practice session | A lesson plan, checked questions and the child's actions | The child's place in the lesson, attempts, grades and completion |
| Parent reporting | Skill summaries, lesson history and the next plan | A weekly update, test preparation status and suggested actions |

### How the system uses AI (F-027)

Only the AI gateway in `backend/app/services/llm/` can contact a model (ADR-002).
The worksheet reader can send an approved image. The AI teacher receives
only the information needed to plan a lesson. The exercise generator gets
a teaching goal. A separate reviewer sees the question without the author's
answer or reasoning.

The gateway uses Pydantic to check the shape, size and allowed values of
each reply. A well-formed reply can still be wrong. The receiving module
checks its meaning before saving anything. Models have no database access.
They cannot assign grades, award coins or send messages directly to a child.

## What the system remembers

PostgreSQL stores the following records. A family identifier limits access
to that family's records. Only the curriculum and exercises that contain
no family information can be shared across families.

| Record | What it contains |
| --- | --- |
| School observation | The confirmed question, method if visible, observed answer, teacher's mark, source and date if known |
| Exercise version | A saved copy of one question, the help available to the child and the rules and checks behind the grade |
| Attempt | The session, exercise version, first answer, hints viewed, retries, final result and time |
| Skill summary | What the child did alone and with help, recent difficulties, last independent check, next review date and source record IDs |
| Lesson plan | The goals in order, supporting observations or attempts, time available, alternatives if the child struggles and a later check |
| Session | The chosen exercise versions, progress, saved answers and completion status |

The learner model can rebuild a skill summary from school observations
and attempts. It keeps the two sources separate. For example, a child
might divide confidently in the app but struggle with written division
at school. Averaging the scores would hide the difference.

A possible explanation belongs to the lesson plan, not the child's record
of achievement. The planner records how to test the explanation and when
to discard it. It can't turn a guess into a fact.

### Example: what an exercise version saves

An **exercise version** is the exact copy of an exercise that the app
used for a lesson. Once the app publishes a version, it never changes it.
Here is an example of what version 1 of a division exercise contains:

| Part | Example |
| --- | --- |
| Maths behind the question | `84 ÷ 7 = 12`. The child must find the result. |
| What the child sees first | `84 ÷ 7 = □` |
| Hint, if requested | “What number times 7 gives 84?” |
| Worked solution, if requested | “7 × 10 = 70. That leaves 14. Two more groups of 7 make 14. So there are 10 + 2 = 12 groups.” |
| Grading rule | Accept a whole number equal to `12`. If the entry isn't a number, ask the child to enter it again. |
| Checks before publication | The solver found exactly one answer, `12`. The blank hides the result. The steps in the solution add up to `84`. |

Suppose the child enters `12` on Monday. The **attempt** records that
answer and points to version 1. If the hint is rewritten on Tuesday, the
library publishes version 2. When the child resumes Monday's lesson or
reports a problem, the app still uses version 1. This also lets a reviewer
see which hint the child actually received.

## How the system prepares a lesson

### How the AI teacher recommends a goal (F-031)

Setup, a completed session, a confirmed worksheet or a change to an upcoming
test starts a planning job. The planner first asks the curriculum which
skills the child can practise. It then sends the AI teacher a short summary
of relevant work, the parent's priorities and the time available.

Here is an example of the information the planner sends and what the
teacher might recommend. The identifiers let the planner check the reasoning.

| Planner sends | AI teacher recommends |
| --- | --- |
| Ten minutes. No upcoming test. | Start with division. Leave time for a question without hints. |
| School observation S17: the child got `96 ÷ 8` wrong. | Try `84 ÷ 7` to see whether the difficulty occurs again. Cite S17. |
| Attempt A42: the child solved `7 × 12` alone. | If division is difficult, ask `7 × □ = 84`. Use A42 to explain why multiplication might help. |
| The child can practise multiplication and division. | If both questions are hard, review multiplication first. Later, try division with unfamiliar numbers. |

The planner checks that S17 and A42 belong to this child and support the
proposed skills. It checks that the lesson fits the time available and
that the app can teach the requested methods. The planner rejects invalid
recommendations. It never sends the teacher's text to the tablet.

### How the planner selects exercises (F-012, F-022, F-023, F-031)

The planner starts with an approachable question, then chooses exercises
for the main goal. It reserves time for an independent attempt and prepares
alternatives in case the child needs help.

If the teacher is unavailable or the plan fails a check, the planner uses
fixed rules. It starts with the parent's chosen focus, then considers
recent difficulties, skills due for review and grade-level topics the child
hasn't tried. A new child can therefore start without an upload or a previous
lesson. The parent sees when the plan comes from grade expectations.

The worker saves the plan with the date, the versions of the child's
settings and skill summaries, and the curriculum and exercise versions.
Before starting a session, the server checks that these still match.
If they don't, it uses the fixed rules and queues a new plan. A late job
cannot replace a session the child has started.

### When to revisit a skill (F-022)

The review scheduler estimates when the child is likely to forget a skill.
The planner uses that date to decide when to ask again. A retry after a
hint counts as practice, not independent success. Before reporting that a
skill has lasted, the learner model looks for an unfamiliar question solved
without help after a delay.

The planner tracks the underlying numbers and method as well as the
displayed question. For example, `7 × 12` and `12 × 7` test the same fact.
Changing their order doesn't establish that the child can apply the idea
to a new problem.

### How an upcoming test changes the plan

The parent supplies a test date and topics or confirms a revision sheet.
The planner works backwards from the test date. It fits the topics into
the remaining sessions and sets aside time for a mix of unfamiliar questions
without hints. The child can pass and get help after that check.

The parent can edit the topics. If the test is tomorrow or the child misses
a session, the planner reduces what it covers rather than extending lessons.
The report distinguishes topics the child handled alone, topics that were
difficult and topics the app hasn't checked. It doesn't predict a grade.
After the test, the planner stops prioritising the test topics. A marked
test can still change the next lesson.

## How a worksheet becomes evidence (F-001, F-002, F-026)

1. The parent previews a photo and removes identifying details. The app
   strips metadata. The server stores the image temporarily and queues a
   reading job with a reference to the image.
2. The reader matches each printed question to the child's working, answer
   and teacher marks. It treats text on the page as data, never as commands.
   The app checks for missing rows and answers attached to the wrong question.
3. The parent sees the proposed matches beside the image. They can confirm
   clear rows together, exclude a row or retake the photo. The preview
   lists anything the app can't use, even if the reader processed the page.
4. The server saves only confirmed observations. A clear question with an
   unreadable answer can guide practice but doesn't count as a mistake.
   A conflicting teacher mark remains unresolved.
5. The server deletes the image and draft and asks the learner model to
   update the affected skills. If no rows are usable, daily practice still
   works from the curriculum and previous attempts.

## How the exercise library works

### How the app creates and checks questions (F-020, F-021)

The library separates the maths from the way a question appears. Both
the AI generator and fixed rules can propose an exercise using the same
set of parts. For example:

```yaml
skill: exact_division
equation: {left: 84, operation: divide, right: 7, result: 12}
hide: result
answer: positive_integer
```

The child sees `84 ÷ 7 = □`. Changing `hide` to `right` produces
`84 ÷ □ = 12`. Both equations are true, but they test different skills.
The checker must know which question the planner requested.

The format can also describe units, linked equations and intermediate
steps. A written division exercise must check the working if the goal is
to assess the method. A correct quotient alone is insufficient.

Before adding an exercise to the library, the worker runs these checks:

1. **Check the request.** Compare the skill, method, difficulty and hidden
   value with the lesson goal and the curriculum.
2. **Solve the visible problem.** Remove the proposed answer. Use SymPy
   and exact arithmetic to solve the remaining constraints. For a single
   answer, require exactly one solution. For multiple valid answers, require
   a rule that recognises all of them.
3. **Check the explanation.** Verify every hint and step of the solution
   against the maths. Build the wording from approved text. Check sentence
   length, vocabulary and names for the child's age.
4. **Check what the child will see.** Compare the displayed notation,
   units and blanks with the problem the solver checked. Test each format
   on the tablet. For new AI-generated combinations, ask a separate reviewer
   to interpret the question without the answer. Reject ambiguity, disagreement
   or a missing review. The reviewer can't override a failed maths check.
5. **Publish one version.** Save the question, help, solution, grading rule
   and check results together. A change creates a new version.

The worker limits retries. If no candidate passes, the planner selects a
checked alternative. If none teaches the required method, it chooses another
goal and leaves the original one marked as unchecked. A new kind of maths
requires a solver, a grading rule and display tests before publication.

## How the tablet runs a session (F-013)

The tablet asks the API to start or resume practice. The server returns the
session ID, estimated duration, progress and current question. It keeps the
answer key on the server. Two simultaneous starts return the same session.

```mermaid
sequenceDiagram
    participant T as Tablet
    participant A as Practice API
    participant G as Grader
    participant D as PostgreSQL
    T->>A: Submit answer, session ID, question ID and request ID
    A->>D: Load session, exercise version and any saved result
    alt Request already processed
        A-->>T: Return saved result
    else New answer
        A->>G: Check answer against saved rule
        G-->>A: Result and allowed next actions
        A->>D: Save request ID, result and progress together
        A-->>T: Show feedback and next actions
    end
```

### How the app grades answers (F-013, F-014)

The grader uses exact fractions and SymPy. It never rounds a value to decide
whether an answer is correct. If it can't read an entry, the tablet asks the
child to enter it again. It doesn't record a maths mistake.

After a mistake the child can request a checked hint, retry or see the
worked solution. The session records which help the child saw. If the
child keeps struggling, it replaces a remaining question with a prepared
alternative. This keeps the lesson within the time the parent set.

The tablet reuses the request ID when it retries a submission. The server
locks the session while it checks the ID and saves the result. It rejects
new answers for a question the child has already finished.

The server saves progress after each action. The child can resume after
an interruption, even the next day. At completion, the server records the
result and queues an update to the learner model. The tablet shows what
the child accomplished and makes clear that extra practice is optional.

### What happens if a child reports a mistake (F-014, F-028, F-006 later)

The child continues practising. The learner model excludes the disputed
result while the server rechecks the saved question and submission.
Maintainers resolve cases the software can't settle. Parents never have
to decide who was right. Each closed case becomes a test, and the learner
model rebuilds any affected summaries.

## What the parent sees

### Weekly update and advice (F-007, F-032)

The reporting module reads the skill summaries and next lesson plan.
It calculates results separately for school and app practice. It shows
one strength, one difficulty and what Knowdom will try next. If the
evidence is incomplete, it says what's unknown. For example:

> Your child solved multiplication questions alone this week. Division
> still took a hint. We'll try a new division question on Friday.
> You don't need to do anything.

The first suggestion for lesson length and frequency is a starting point.
Later changes need a reason, such as a pattern of unfinished sessions.
If several teaching approaches fail, the report shows examples and suggests
one action, such as asking the school which written method the class uses.

The app supplies all figures. An optional AI writing step may phrase the
parent's update in their language. It cannot supply numbers, links or
markup. If that step fails, the app uses prepared wording.

### Reminders (F-033)

The parent controls timing and can turn reminders off. A week without
uploads doesn't trigger an alert.

## Security, deployment and operations

### Family access (F-008, F-010)

Parents sign in to manage the account and give consent. A child unlocks
a paired tablet with a PIN. The server checks family membership and role
on each request. A child session cannot call parent operations. The server
limits sign-in and upload attempts and locks the PIN after repeated failures.

### Language and notation (F-029)

The web app selects approved messages by key. German is the default.
Automated checks verify that every message also has an English translation.
Changing the interface language preserves German school notation, including
the decimal comma (ADR-006).

### Rewards (F-024, F-030)

The server records each reward once, together with the version of the
rules that determined the amount. A daily limit caps earnings but never
blocks practice. Reports earn no coins. Children cannot spend coins (ADR-009).

### Hosting, retention and recovery (F-001/F-026)

The web app, API, worker and PostgreSQL run on an OVHcloud server in
Germany. This keeps operations simple but makes the host a single point
of failure. Two private storage areas at Scaleway in Paris separate
temporary schoolwork from encrypted database backups.

Photos and raw drafts never enter database backups, logs or queued jobs.
Delete them on confirmation or within one hour of upload, whichever comes
first. Block access at the deadline even if deletion is delayed. A worker
must check expiry and family deletion before saving a late result.
Recovery must reconcile deletions before reopening access.

All model processing must take place in the EU. Verify the provider's
actual processing route before sending family data. Exclude child identifiers,
prompts and page contents from logs and analytics. Use no third-party trackers.

## How to verify the design

| Scenario | What the system must demonstrate |
| --- | --- |
| A new family uploads nothing for two weeks. | The child can start every day. Later lessons reflect earlier independent answers and use more than one question format. |
| The model is offline. | Start, help, grading and resume work from checked content. Missing test topics remain visible. |
| A question has the right answer but the wrong blank. | The library rejects it before a child can see it. |
| The tablet loses the response to a submission. | Retrying returns the same result, with one attempt and at most one reward. |
| A parent deletes the account during photo processing. | Neither a late job nor a backup restore brings the family's data back. |

Measure how often children finish without adult help, how much time parents
spend supervising and whether children later solve unfamiliar problems alone.
Compare those results with marked schoolwork on the same topics.

Two questions still need experiments. How reliably can the reader match
handwriting to the right question on unfamiliar pages? When does AI produce
better practice than fixed rules? Compare both approaches on the same tasks.
Include rejected drafts and retries when measuring preparation time and
cost per usable lesson.
