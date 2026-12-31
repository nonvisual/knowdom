# What the exercise help teaches today

Adult review for [#234](https://github.com/nonvisual/knowdom/issues/234) and
[the teaching decision](../decisions/DEC-I234-teaching-audit.md). This is a
baseline of the published learner experience at `a5d9cbc`, **before** the
teaching changes. It does not evaluate those changes or show that a child learned. The
numbers below are synthetic: they are checked examples already supplied by the
app, or representative questions in a published format, not a family's work.

## What should change first?

1. **Keep a worked example separate from the live answer.** The multiplication
   and inverse-division examples currently solve the question on screen. Their
   first step can still be useful as a hint. Preserve the hint; use a different
   fact for the example and look for an unassisted answer on a fresh fact before
   treating assisted success as transfer.
2. **Show the step that a learner is likely to miss.** Mental addition and
   subtraction examples show a checked result, not how to reach a ten or
   hundred. Neighbour help explains strict boundaries but tells the child to
   count all the way from zero. Illustrate the local step; include an exact
   multiple, a between-multiples case and a boundary at zero or 10,000.
3. **Make the retry fit the mistake and the format.** School inline addition
   gets a column hint; exact and remainder division share a check that assumes
   the learner already has a quotient. Comparison needs an equality case and
   an unequal-length case, not just two same-length examples. The second-miss
   reveal gives the result, not a worked correction.

## Generated rounds: the main mission and side adventures

Receipt-free practice uses the same eight curriculum skills and coaching
renderer. The comparison, neighbour and mental examples below are the checked
examples selected by the [curriculum registry][registry]. Before an answer,
the learner can request a hint, then an example. A guided replacement can
start with help already visible.

| Published format and live sample | Current hint → example (DE / EN) | What an adult should check |
| --- | --- | --- |
| Mental addition, inline: `247 + 386` → `633`; also no crossing, e.g. `23 + 14` | `Zähle erst die Hunderter dazu …` / `Add the hundreds, then the tens, then the ones.` → `38 + 24 = 62`; alternate `46 + 27 = 73` if the live answer is `62` | Separates example from question, but neither shows splitting `24` or bridging `58 → 60`. The two-digit example never demonstrates the hundreds named in the hint. |
| Mental subtraction, inline: `243 − 87` → `156`; also no crossing, e.g. `64 − 21` | `Ziehe erst die Hunderter ab …` / `Take away the hundreds, then the tens, then the ones.` → `64 − 28 = 36`; alternate `72 − 35 = 37` if the live answer is `36` | Nothing models why `44 − 8` can go via `40`; typing the sample result is not the task. |
| Multiplication, inline: `6 · 8` → `48`, including reversed factors | `Schau auf die Gruppen …` / `Look at the groups. Do you need more or fewer?` with `6 · 5 = 30` → also `6 · 3 = 18`, then `6 · 8 = 48` | Useful known fact, but the hint does not say how to choose the missing groups. The example says to add the two results, then prints the live answer and directs the child to enter it. |
| Exact division, inline: `48 : 6` → `8`; one input | `Denk rückwärts …` / `Think backwards. What times the second number makes the first?` with `6 · 5 = 30` → `6 · 3 = 18`, then `6 · 8 = 48` | Relates division to multiplication; “Count the groups in both parts” does not name which factors count the groups. The last line exposes `8` beside the answer box. |
| Compare: `8.764 □ 8.647` (`>`); also `99 □ 100` (`<`) and `1.001 □ 1.001` (`=`) | Compare digit count first, then scan left to right / `von links nach rechts` → `42 < 47` (or `73 > 71` when the live pair is `42` and `47` in either order). The open side faces the larger number; both locales name `=` for equality. | Example is independent of the question. It does not mark the decisive digit or model equality or different lengths. The retry mentions only the first differing place. |
| Neighbouring tens / Nachbarzehner: `78` → `70 · 80`; exact `80` → `70 · 90` | Count from `0` in steps of `10`; exclude the target / `Die Zahl selbst zählt nicht mit.` → below/above `22`: `20`, `30`; exact `20`: `10`, `30` | Exact and non-exact examples differ appropriately, but the example states endpoints rather than finding them. Zero-based counting is particularly costly for high targets in steps of ten. |
| Neighbouring hundreds / Nachbarhunderter: `3.467` → `3.400 · 3.500`; exact `8.000` → `7.900 · 8.100` | Same rule in steps of `100` → below/above `225`: `200`, `300`; exact `200`: `100`, `300` | Check `1` and `9.999`: `0` and `10.000` can be valid neighbours. The sample does not teach either edge. |
| Neighbouring thousands / Nachbartausender: `3.467` → `3.000 · 4.000`; exact `8.000` → `7.000 · 9.000` | Same rule in steps of `1.000` → below/above `2.250`: `2.000`, `3.000`; exact `2.000`: `1.000`, `3.000` | Helpful contrast with hundreds, but use of the step remains implicit in the worked answer. For any step the generator tries its next sample if both neighbours would match the live answer. |

Multiplication and division facts are constructed from checked products
([fact builder][facts]); the starting fact may use `10`, `5`, `2`, or fall back
to `1` to avoid giving away a division quotient in a hint. The held question
and choice of help are separate from the graded answer. Both locales use
German-style math punctuation (`8.764` even in English); ask whether English
readers understand it as a thousands separator.

## School rounds: fresh work and reinforcement

Worksheet-derived rounds use the same [numeric runner][runner], but do not
offer a pre-answer hint or a worked example. School division's explanation of
the remainder fields is visible before answering. The retry text below is
shared across worksheets and available in DE and EN. Examples in this table
are questions and expected reveals, **not** pre-answer examples.

| Published format | Representative question → reveal | First retry (summary in DE / EN) and gap |
| --- | --- | --- |
| Inline and column addition; two or three terms | `27 + 38` → `65`; stacked `247`, `386`, `+ 51` → `684` | `Beginne bei den Einern … nächste Spalte.` / Start with ones and carry to the next column. Useful for stacked terms, mismatched for inline work. No carry marks or intermediate sum to follow. |
| Missing first or second addend; inline only | `□ + 27 = 43` / `27 + □ = 43` → `16` | What needs adding to the visible number to reach the total? Neither locale demonstrates counting up or reversing with subtraction. |
| Inline and column subtraction | `64 − 28` → `36`; stacked `402`, `− 185` → `217` | `Ziehe Zehner und Einer getrennt ab …` / Subtract tens and ones separately and regroup. No illustration of borrowing through a zero or of hundreds in a column question. |
| Inline and column multiplication | `6 · 8` → `48`; stacked `24`, `· 13` → `312` | Split a factor and add the products. Useful starting idea; no model of the split or of aligning partial products. |
| Division with zero or nonzero remainder; printed layouts both render inline | `56 : 7` → `8 R 0`; `58 : 7` → `8 R 2` | `Kein Rest? Schreib 0 nach dem R.` / `No remainder? Put 0 after R.` On retry, multiply back, add the remainder, and keep it below the divisor. Explains how to check, not how to find the quotient. |
| Comparison with `<`, `=`, `>`; matching and different digit lengths | `8.764 □ 8.647` → `>` | Start at the biggest place and look for the first differing digit. No explicit instruction for equality, unequal lengths or which way the sign faces in this retry. |
| Neighbouring hundreds and thousands (not tens on worksheets) | At `8.000`, hundreds → `7.900 · 8.100`; thousands → `7.000 · 9.000` | Find the closest multiple below and the closest above. Two labelled fields preserve order; exact-boundary exclusion is only implicit. |

The [worksheet contract](../17-worksheet-practice.md) lists what can enter this
pipeline. Unsupported rows such as place-value grids, writing number words
and other non-numeric formats are not additional child exercise types.

## What happens after a mistake or a report?

- **Retry and reveal:** after one wrong answer, Continue returns to the same
  question with a generic method hint for its type, not a hint about the
  particular error. Saved pre-answer guidance can appear alongside it. Invalid
  input is separate from a wrong mathematical answer. After the second wrong
  answer, the screen shows the key (number, sign, ordered pair, quotient with
  remainder for school division), then Continue advances. It does not show
  the child's preceding answer or work through the correction.
- **Recovery and return:** generated rounds may replace an unattempted
  question with an easier guided one, then a different question for unassisted
  practice after guided success, or offer familiar warm-up work if no suitable
  match is available. If there is no remaining slot, there is no such recovery
  inside that round. School rounds continue through the saved questions.
  Taking a break returns home; “We haven’t learned this yet” is a separate
  generated-round action before the first attempt, not a counted miss.
- **Child report:** after a graded attempt, “Stimmt etwas nicht?” /
  “Something wrong?” offers answer, wording or rule. This is a fixed-choice
  report about the attempt, not live feedback on a hint and not an appeal that
  changes the verdict on screen. Sending acknowledges receipt and lets the
  child continue. The backend checks the frozen rule for eligible answer
  disputes; a maintainer handles unresolved cases, not the parent.
- **Adult result:** practice history can show the task, attempts, solution,
  outcome and whether a hint or example was shown. It does not show the
  instruction the child read or establish how the child reached the answer.
  In particular, “Rechenbeispiel angezeigt” / “Worked example shown” is not
  evidence of independent problem solving.

## What the proof covers

- **Inspected:** actual publication and rendering branches and both locale
  catalogs, including fallback examples, all answer controls and help/reveal
  surfaces above. The matrix is not a screenshot replay of every combination.
- **Real browser, simulated replies:** the bilingual
  [new browser cases][browser] exercise ordinary comparison hint → separate
  example → reload → wording report → retry, and worksheet division
  wrong answer → retry with remainder → reveal → next question. The
  F-013 siblings cover worksheet comparison, exact-boundary hundreds and
  both missing-addend layouts. The browser cases do not prove backend
  persistence for the simulated replies.
- **Real local stack, synthetic family:** the F-013 worksheet resume/reveal
  journey also runs against the API and Postgres, with a fake worksheet
  reader. This is proof of the product path, not of reading actual worksheets.
- **Not established:** learning, confusion, willingness to ask for help,
  independent transfer, classroom use, and every format-by-locale or
  error/reload combination in a browser. In adult review, ask the learner
  proxy to explain the next step before typing, then try a fresh independent
  question. Compare that with a scripted learner who simply copies the last
  line.

[registry]: ../../backend/app/services/curriculum_skills.py
[facts]: ../../backend/app/services/daily_practice.py
[runner]: ../../frontend/src/features/mission/NumericRunner.tsx
[browser]: ../../frontend/src/features/kidAuth/ExerciseGuidance.e2e.ts
