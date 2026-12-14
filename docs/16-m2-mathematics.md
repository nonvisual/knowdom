# M2 mathematics backlog and exit criteria

[M2 #14](https://github.com/nonvisual/knowdom/issues/14) expands the
[M1 addition journey](14-m1-first-photo-contracts.md). Under [DEC-022](09-decision-log.md#dec-022--require-explicit-m2-mathematics-coverage)
each target below needs a path from confirmed work to verified practice.
These are planning IDs for splitting work into issues, not GitHub issue numbers.
Keep the [integrated M2 journey](12-mvp-vertical-milestones.md#m2--realistic-schoolwork-still-produces-trustworthy-practice)
as a separate exit requirement.

## What should happen after a photo?

For a worksheet showing `84 : 4` split into `80 : 4` and `4 : 4`, the
parent reviews **A3, division, semi-written**. After confirmation the child
practises that method on new numbers, for example `96 : 4` split into
`80 : 4` and `16 : 4`. They enter `20`, `4`, then `24`. The parent sees
one resolved exercise in the linked result. A correct answer to a mental
division fact would not demonstrate this method.

Keep the operation and method with the confirmed topic through template
selection and reporting. Use visible evidence: a multiplication sign alone
does not establish the column algorithm. For ambiguous work use the existing
review and correction path. Never silently substitute addition, infer an
unseen strategy or mark an unsupported topic practised.

## Arithmetic work packages

Each cell is required unless explicitly reserved. A2, A3 and A11 each
need **four** operation cases. A11 covers representations, inverse relationships
and choosing an operation in context. It complements the methods below.

| Package | A2 mental | A3 semi-written: required working → result | Written algorithm |
| --- | --- | --- | --- |
| M2-M01 Addition | `48 + 7` bridge ten | `46 + 27`: add 20, then 7 → 73 | A4 align columns, enter carries and result |
| M2-M02 Subtraction | `62 − 8` cross ten | `83 − 26`: subtract 20, then 6 → 57 | A5 regroup by place, enter changed digits and difference |
| M2-M03 Multiplication | `7 × 8`, then `7 × 80` | `23 × 4`: `80 + 12` → 92 | A6 `23 × 14`: enter shifted partial products 92 and 230, then 322 |
| M2-M04 Division | `56 : 7` via inverse fact | `84 : 4`: `20 + 1` → 21 | A7 reserved for Level D; excluded from M2 |

Use quick single answers for mental facts. Include a guided variant for
each A3 case and A4–A6. Supply the method and split when grading specific
steps. For example, on `46 + 27` ask for `46 + 20 = □`, then `□ + 7 = □`;
reuse the child's first value. Column tasks need place labels and explicit
carry, regrouping or partial-product fields where applicable. A final-only
M1 A4 template does not demonstrate carrying.

Apply the [staged interaction](15-staged-answers.md) to each guided variant:
required fields before the total, editable working, one complete submission,
one guided retry and one exercise outcome. Each layout needs its own reviewed
field dependencies, private keys, acceptance rules, hints and reveal.
The division layout cannot grade subtraction or column work. Allow alternative
methods only when the exercise explicitly supports their verified answer forms.

### Progression and feedback to demonstrate

| Operation | Generate from simpler to harder | Independent check and example feedback |
| --- | --- | --- |
| Addition | No carry → one carry → successive carries | Check place sums and total. If `47 + 28` gives `65`, ask where the ten from `7 + 8` goes. |
| Subtraction | No regrouping → one exchange → across zero | Check each exchange preserves value and difference + subtrahend = minuend. For `52 − 28 = 36`, prompt exchanging a ten rather than subtracting smaller digits from larger. |
| Multiplication | Facts → single-digit multiplier with carry → two-digit multiplier | Check each place-weighted partial product and the whole product. For `23 × 14` with second row `23`, highlight that `1` represents ten. |
| Division | Inverse facts → exact splits with familiar multiples → less obvious exact splits | Check positive divisor, each part and recomposition. For `84 : 4` with `19,2,21`, ask whether `19 × 4` gives `80`. |

Use reviewed difficulty bands per method, with explicit operand bounds and
features such as number of exchanges. Generate boundary cases and vary values
within each band. Preserve the photographed skill as difficulty changes.
Do not treat a harder method as a new band of the easier one. Test band
selection with fixed inputs; adaptive scheduling across days belongs to M3.
Hints above illustrate intent: localize reviewed templates, target only an
observed mismatch and fall back to a general verified hint if its cause is
unclear. Never diagnose a misconception from a final number alone.

## Remaining Grade 4 work packages

Use the [Brandenburg Level C crosswalk](13-brandenburg-grade-4-mathematics.md)
for the meaning of each ID. Each listed ID needs its own evidence even when
templates share a renderer. Examples below suggest the first test cases.

| Package | Required IDs | Example progression and check |
| --- | --- | --- |
| M2-M05 Numbers and expressions | A1, A8, A9, A10, A12 | Place values and ordering → rounding and estimates, divisibility and squares, precedence with and without parentheses. Compare `3 + 4 × 2` with `(3 + 4) × 2`. |
| M2-M06 Measurements | B1–B7 | Length, mass, time, money and capacity → conversions and contextual problems; count unit cubes for volume. Check dimensions, exact values and requested units. |
| M2-M07 Fractions | D1 | Recognize equal parts → find familiar fractions of quantities, e.g. three quarters of 20. Check the whole and equal partition. |
| M2-M08 Geometry | C1–C7 | Identify lines, shapes and solids → count perimeter and area units, interpret views, maps, symmetry and transformations. Verify diagrams against their underlying coordinates or counts. |
| M2-M09 Word problems | E1, E2 | One operation → two linked operations. Review the situation-to-plan mapping; vary slots and verify both steps and the requested quantity. |
| M2-M10 Relationships | F1–F5 | Match situations and expressions → compare terms, solve and check equations, continue patterns and complete proportional tables. Check substitution and relationships. |
| M2-M11 Data and chance | G1–G4 | Match tables and charts → compare frequencies, enumerate choices and compare chances from supplied outcomes. Recompute from the source data. |

Use structured prompts (including diagrams and tables) with the four existing
answer types. Review the seven cross-cutting competencies in the crosswalk
alongside the tasks. Record what each task actually demonstrates: choosing
the correct net does not demonstrate physically building a solid. Flag
unassessed skills for human review rather than claiming full mastery.
Keep D2–D6 and A7 outside the Level C target.

## Implementation order and definition of done

1. **F-025/F-002:** Review the target list, mapping examples, method distinctions,
   prerequisites, bounds and migration from v0.1. Pin a versioned coverage
   checklist independently of the generator registry. Preserve M1 fixtures.
2. **F-013/F-014:** Prove staged entry on A3 division first. For each package
   above, split into focused issues by method or topic. Include the confirmed
   worksheet, runner, verifier and feedback together in acceptance criteria.
3. **F-020/F-021/F-022:** For every target supply a reviewed template, seeded
   variants, independent exact oracle, valid and invalid examples per band,
   common error, hint, reveal and frozen dispute replay. Prove a single
   confirmed topic can supply 12 distinct verified exercises without copying
   the worksheet or padding with unrelated skills. Keep started missions fixed.
4. **M2 exit:** Attach the report below, plus a recorded mixed worksheet journey
   showing all four operations across the confirmed work and practice, including
   guided division. Exercise all four input types across the M2 journey.
   The recording illustrates the flow; automated cases cover the full matrix.

### Coverage test (required for M2 exit)

In `knowdom verify-exercise --suite all`, compare expected targets with
**executed** cases by curriculum version, topic, operation, method, layout and
reviewed band, using only applicable dimensions. Validate the checklist against
the crosswalk and arithmetic matrix first. Do not derive expected rows from
registered templates. Require coverage even if the global sample count passes.

Publish a report for the tested commit linking each row to its confirmed
fixture, template version, generated cases, oracle results, grading and
feedback tests, runner and mission evidence. Join the suite results with
`knowdom check` and the M2 browser evidence. Fail M2 for a missing, skipped,
unverified or failing row. Prove the check fails when multiplication is
removed, A3 division is replaced by A3 addition, a harder band has zero
samples, or guided A4 is replaced by final-only A4. Changing required coverage
needs a reviewed scope decision. This gate is additional to the
[verification charter](05-verification-charter.md), not a change to M1.
