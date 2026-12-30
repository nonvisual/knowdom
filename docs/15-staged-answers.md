# F-013 — Enter working before the final answer

**Approved first exercise.** [DEC-021](09-decision-log.md#dec-021--let-children-enter-working-before-the-final-answer)
records the requested interaction. [The split division decision](decisions/DEC-I154-graded-split.md)
sets the number range, lesson mix and dispute policy. M1 still uses one
numeric answer for A4. Division is the first worked example for the
[M2 guided methods](16-m2-mathematics.md#arithmetic-work-packages).
The three fields and exact split below are specific to this layout.

## What the child does

**84 : 4 = □**. The exercise gives the split **84 = 80 + 4** and explicitly
asks the child to use it. Keep the question and completed rows visible.

| Screen | Child enters | What becomes available |
| --- | --- | --- |
| `80 : 4 = □` | `20` | The second row, `4 : 4 = □` |
| `4 : 4 = □` | `1` | The final row, `20 + 1 = □`, beside the original question |
| `20 + 1 = □` | `21` | Submit the three answers together |

The addends on the last row **come from the child's entries**. Before submission
they are working, never marked correct. For example, entering `19` and `1`
shows `19 + 1 = □`, not `20 + 1 = □`. Do not display a completed false
equality as feedback. Use a single final input for the sum and original quotient.

Advance on explicit confirmation of a complete, well-formed number, never on
the first digit. Move focus to the next labelled input. Show progress in words
as well as visually. Allow back navigation; changing an earlier value clears
the dependent total and keeps the independent other quotient. Block a later
row while an earlier required value is missing. Apply the same rules to touch,
keyboard and assistive input. Use reviewed German and English i18n keys.

**Why one check at the end?** The child can revise a strategy without spending
a retry on each row. The trade-off is that an error can carry into the sum.
On the first incorrect submission, focus the earliest wrong row, retain the
work and give one verified hint for it (e.g. use multiplication to check
the quotient). A second failure reveals the verified rows and sum. There is
one reportable verdict per submission, no partial credit or per-row rewards.

This teaches a **given split**, not choosing a strategy. `40 + 44` would
also work for `84`, but `10` and `11` answer different prompts. Do not apply
this key to a question inviting any split. Free decomposition, remainders and
the written division algorithm (reserved A7) require different exercises.

## Exercise and answer contract

Use an optional, versioned layout over existing numeric inputs. An absent
layout means the existing single response. For `a3_split_division_v1`:

- **F-020 draft:** reviewed A3 template, dividend `n`, divisor `d`, ordered
  parts `a,b`. No keys, arbitrary expressions, generated labels or branching.
  Bind the template to the reviewed taxonomy version and difficulty bounds.
- **F-021 publication:** check positive integers within bounds, `a+b=n`,
  both parts exactly divisible by `d`, and the supported layout and topic.
  Independently derive `left=a/d`, `right=b/d`, `total=n/d` with exact
  arithmetic and prove `left+right=total`. Reject the entire draft on any
  failure; use normal regeneration and verified fallback. Freeze the ordered
  field IDs, numeric acceptance rules, private composite key and verifier
  trace with the exercise. The public payload contains operands and layout,
  never keys, prefilled quotients or future hint/reveal content.
- **F-013 submission:** on the existing mission exercise attempts endpoint,
  send the entire answer for the current phase. Example answer value:
  `{"layout":"a3_split_division_v1","left":"20","right":"1","total":"21"}`.
  The server selects the frozen layout by exercise identity. Reject missing,
  duplicate, unknown, malformed or mismatched fields (including a scalar
  shortcut) as `422 invalid_answer`, without consuming a try. The runner
  controls entry order; the server checks completeness, not keystroke order.
- **F-014 grading:** normalize each field under its own frozen integer rule.
  Accept iff **all three** match their respective keys. Neither the final
  quotient alone nor a sum consistent with wrong parts suffices. Store one
  normalized answer, phase, latency and verdict before feedback. For F-028
  replay the full answer against the original layout, rules and keys, including
  after a template change. Preserve the existing dispute and remediation rules.

## Mission boundaries

Row changes are local draft edits. On lock or close discard unsent values.
Resume from the server: an unsubmitted exercise starts at row one; a persisted
first failure restores the submitted values and hint in retry; a resolved
exercise never reopens for another attempt. Reconcile a lost response before
allowing further edits. Identical resends for the same mission, exercise and
phase replay the result; conflicting payloads fail with `409 idempotency_conflict`.
Apply normal session, expiry, export and erasure rules to the complete answer.

Count one exercise in the mission. Only resolution feeds existing outcomes:
all correct first time → Good; corrected on retry → Hard; reveal → Again.
Apply the existing topic/day limits, extra-mission exclusion and reward policy
once at exercise level. Count row-entry time in exercise latency. Check the
~10-minute target with a mixed mission; do not turn 12 exercises into 12
three-row tasks by default or count rows toward the exercise quota.

## Acceptance evidence for implementation

| Check | Expected evidence |
| --- | --- |
| F-021 / PBT-002 | Independent golden case above; generate valid splits; reject zero divisor, nonintegral part, bad sum, wrong topic and out-of-range operands before publication. |
| PBT-011 | `20,1,21` passes; `19,2,21`, `19,1,20`, `1,20,21` and `20,1,22` fail. Missing total and total-only fail validation without a verdict. |
| Runner / PBT-017 | Generate forward/back/edit/lock sequences. No premature final input, key leakage, stale sum or attempt on navigation. Existing four input types still work. |
| F-012 / F-013 recording | In both locales show gated rows, edit, submit, resume after a failed first try, correct on retry, and a separate reveal path. Demonstrate one mission slot and no duplicate effects after a lost response. |
| F-014 / PBT-018 | Report a rejection with a correct total but wrong part; no automatic overturn. Replay a wrongly rejected fully correct tuple, prove eligibility for maintainer correction and keep a regression case. |
