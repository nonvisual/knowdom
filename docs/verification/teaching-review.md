# Can a child use the help to take the next step?

Use this review before trying the exercises with a child. The synthetic
learners test what Knowdom does in response to specific actions. An adult
familiar with primary maths must judge the explanations. Neither check
measures how much a child learns.

## What to compare

Run `uv run --locked knowdom test-postgres --teaching-audit` with local
PostgreSQL tools available. Save the output separately for each revision.
The fixture uses disposable families and a simulated Berlin clock. It
checks the API responses and saved results. Use the F-013 browser recordings
to review layout and wording in both languages.

Start with the same learner actions on the [original build](https://github.com/nonvisual/knowdom/commit/a5d9cbc795770e457c6bdeb93810ff6ef55c1a2545bb2cde0643a4984e4c87fd)
and on the candidate. Keep the actual questions from each run. When the
planner changes the numbers, compare the mathematical step required.
Treat a missing opportunity as untested. Never count a scripted correct
answer as a successful explanation.

| Learner | Look at | Question for the reviewer |
|---|---|---|
| Confident | Independent answers and the next challenge | Is there a fresh challenge without a sudden jump? |
| Developing | Carrying, borrowing, and a similar problem without regrouping | Can you point to the step that crosses the boundary? |
| Confuses nearby products | A nearby table answer, retry and follow-up | Does the hint help reconstruct the fact? |
| Struggles with division | Wrong quotient despite a familiar multiplication fact | Is the connection to multiplication visible? |
| Confuses place values | Tens, hundreds, thousands and exact multiples | Is the required step clear? Can you start near the target? |
| Always asks for examples | Every available example and the resulting progress | Can you tell when the tutor supplied the answer? |
| Frustrated | Repeated errors, pause and return | Can the learner leave without another attempt or a penalty? |
| Returns after a week | First lesson back and unfinished work | Is today's workload manageable without extra catch-up? |

## How to review a recording

1. Pause before the hint. Solve the question independently and write down
   the operation, the expected answer and the part likely to be difficult.
2. Read the hint aloud. Say what a child could do next using only that hint.
   Flag vocabulary that needs an adult to explain it.
3. Check every line of the worked example. Does it demonstrate the difficult
   step? Does it accidentally solve the original problem? If the tutor
   deliberately gives the solution, check how the result is reported.
4. Follow a mistake through retry and reveal. Check the original question,
   feedback, parent result and next task for agreement. Try the controls
   using touch and keyboard.
5. Record the revision, scenario, locale, example, first confusing step,
   expected correction and verdict: **usable**, **revise** or **unobserved**.
   Keep the evidence synthetic. Leave the verdict blank until reviewed.

## Additional checks for graded split division

For `84 : 4` split into `80 : 4` and `4 : 4`, enter `19`, `2`, `21`.
The total is right. Both parts are wrong. Check that the tutor directs
attention to the first part, allows another attempt and restores submitted
work after a lock. Change `19` to `20`: the independent `2` must remain and
the total must clear. Try `20`, `1`, `21` on retry. In another run, exhaust
the retry and check all three revealed numbers. Each run should produce
one resolved exercise. A plain division problem on a worksheet must never
be enough to select this method.

Stop the affected review for any false verdict, incorrect step, leaked
private key, lost submitted work or way to get stuck. Save the smallest
synthetic reproduction and rerun it after repair. Keep human review open
for confusing or unobserved explanations even when the automated suite passes.
