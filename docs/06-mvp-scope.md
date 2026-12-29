# Knowdom MVP: family user stories

These are the business requirements for the [school-aligned tutor](01-product-vision.md).
The numbers identify family outcomes, not a delivery sequence. All five belong
in the MVP. **MVP-2 is the daily experience the others support.**

## MVP-1 — Set up and delegate

**As a parent, I want to tell Knowdom enough about my child's schooling once
so that I can leave the daily choice of practice to the tutor.**

- After consent and setup, the child can start with grade-appropriate work
  even if the parent has no worksheet and doesn't know the current topic.
  Knowdom makes clear when it is using grade expectations rather than known schoolwork.
- At setup the parent can **share recent schoolwork** or **let Knowdom
  choose**. The first lesson finds a comfortable starting point without
  waiting for photo processing. It doesn't grade the child on everything
  expected by year end.
- The parent tells Knowdom when practice fits and confirms a suggested plan.
  Knowdom can suggest shorter sessions after repeated unfinished missions.
  A parent must accept a change before it affects the schedule.
- The parent can change the focus by confirming topics from another page,
  let Knowdom choose again, or adjust the routine. No daily approval is needed.
- If no new schoolwork arrives for two weeks, the child still has useful
  practice informed by earlier work and recent performance.

See the [proposed first-use flow](03-system-design.md#first-use-from-parent-setup-to-the-childs-first-lesson-f-005-f-012)
for the steps on the parent's phone and the child's tablet.

## MVP-2 — Practise independently

**As a child, I want to know what to do today, get help when I'm stuck and
finish feeling that I made progress.**

- The child can start today's practice without an adult choosing a topic or
  explaining the instructions. The child knows roughly how long it will take.
- The child can ask for help before answering or say the class hasn't
  covered a topic. Neither counts as a wrong answer.
- Each exercise has a verified answer and fair grading. If a hint and a
  worked example don't help, Knowdom guides the child through an easier
  problem. The child can report a suspected error and continue.
- Resume an interrupted lesson the same day. On a later day, keep completed
  work and fit any unfinished goals around today's priorities. Never add
  missed minutes to today's lesson.
- The child can see what they accomplished and how the kingdom progressed,
  even on a hard day. Only the main mission completes the scheduled goal.
- Choose optional side missions before or after the main mission and on
  days off. The child chooses the kind of adventure. Knowdom chooses the
  maths and difficulty. Switch between one saved main and one saved side without losing
  the current question, retry or help.

## MVP-3 — Adapt practice to what the child needs

**As a parent, I want practice to change as my child learns so I don't have to
diagnose mistakes or decide what to repeat.**

- From one upload, a parent can confirm some or all recognised topics
  or review individual answers. Confirming topics guides the next lesson
  without recording school answers or marks. It leaves an active lesson
  or completed day unchanged.
- A parent can share a worksheet or marked test. After confirming an example, the child
  can practise similar examples with different numbers. Preserve the method
  when it matters: a correct total alone doesn't show how the child divided.
- Track the method as well as the skill. Resolve each step before the next
  one and distinguish steps the child solved from those Knowdom showed.
- When a worksheet introduces a new way to practise a skill, Knowdom first
  tries to reproduce the method with the tools it has. Once it can check
  the pattern, the child can practise it again without another upload.
- If Knowdom can't display a task, accept the required input or check the
  work, the parent sees which part is missing. Knowdom records the gap for
  later review. Other practice continues, but it doesn't count as having
  checked the missing method.
- On a mixed page, use the parts the family can confirm. Explain what could
  not be used. An unclear answer is not a mistake. If nothing is usable,
  offer a way to try again and keep everyday practice available.
- Keep school results distinct from in-app attempts. Use both to balance
  current work, earlier difficulties and material worth revisiting. Distinguish
  independent answers from retries and answers given with help.
- When a difficulty repeats, vary the question or revisit a prerequisite.
  When the child succeeds alone, check later with an unfamiliar example
  before treating the skill as secure.

**Example:** A child answers `96 ÷ 8` incorrectly at school. Offer a similar
division at the same difficulty and a related missing-factor question. If the
child recalls multiplication facts but struggles to divide, focus on the
connection between the operations. One wrong answer cannot settle the cause.

## MVP-4 — Prepare for an upcoming school test

**As a parent, I want to share a test date and topics so my child can prepare
without me planning each evening.**

- The parent can name the material or share a revision sheet. Show the
  remaining sessions, what fits and what will go unchecked. The family can
  reorder priorities. A new test never reopens a completed lesson.
- With several days left, the child gets a mix of targeted practice and a
  chance to try unfamiliar, mixed questions without hints. If the test is
  tomorrow or a session is missed, prioritize what fits in the remaining time.
- Before the test, the parent can distinguish demonstrated skills, remaining
  difficulties and topics not yet checked. Knowdom does not promise a grade.
- After the test, everyday practice resumes. A corrected test can reveal
  difficulties missed in practice and change what the child works on next.

## MVP-5 — Know when to help

**As a parent, I want a short answer to “How is my child doing, and do I
need to do anything?” without reviewing every exercise.**

- A weekly update names a strength, what needs more practice and what Knowdom
  will do next, where evidence permits. It distinguishes school results from
  practice trends and explains when there is too little information to tell.
- Recommend a manageable session length and frequency. Explain whether this
  is a starting suggestion or a change supported by the child's recent work.
- If practice is going well, say that no action is needed. If a difficulty
  persists despite different approaches, suggest one concrete action and
  show the relevant examples. Never present a suspected cause as a diagnosis.

## How the family can judge value

| Question | Evidence to look for |
| --- | --- |
| Is the child more independent? | Ask the parent about reminders to start and help during practice separately. An unused hint doesn't prove the child worked alone. |
| Is the parent doing less work? | Time spent choosing, preparing, supervising and checking practice compared with the family's previous routine. |
| Is learning lasting? | Independent success on unfamiliar questions after a delay, including skills previously solved only with hints. |
| Is practice helping at school? | Compare later marked work and test grades on similar material with earlier results. Investigate gaps between app and school performance. |

These observations help families judge progress. A single grade cannot show
that Knowdom caused a change. The MVP supports school teaching; it does not
replace the teacher or promise to reproduce every worksheet layout.

## Out of scope

The MVP is for one child, one subject and one region. Other subjects, social
features, school administration, unrestricted child chat and spending coins
are outside this scope.

See [pilot safeguards](verification/pilot.md) for the conditions on real-family use.
