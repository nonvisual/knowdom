# Extensible exercise types

[DEC-I149](decisions/DEC-I149-exercise-contract.md) approves typed, versioned
exercise contracts and separate grade profiles. For the first comparison
release, see the approved [curriculum scope](decisions/DEC-I152-comparison-scope.md),
[review policy](decisions/DEC-I152-mixed-page-review.md), its
[partial-row update](decisions/DEC-I152-partial-row-confirmation.md),
[ordered reading decision](decisions/DEC-I152-revert-row-localization.md),
[coverage decision](decisions/DEC-I152-confirm-readable-partial-pages.md),
[attempt policy](decisions/DEC-I152-comparison-attempts.md), and
[client rollout](decisions/DEC-I152-client-rollout.md). Neighbouring multiples
use the approved [strict-neighbour convention](decisions/DEC-I155-neighbouring-multiples.md).
The other exercise families and their grading conventions below are proposals.

Example 1 contains number words and a place-value table, comparisons, and
neighboring hundreds and thousands. The worksheet parser tried to fit them
into the current four arithmetic operations. A type should be supported end
to end before extraction can turn it into practice.

## Separate the four decisions

| Dimension | Example | Owner |
| --- | --- | --- |
| Exercise type: what is being asked and what makes an answer correct? | Compare two natural numbers | Versioned exercise contract and exact grader |
| Curriculum skill: what is being practised? | A9 ordering and comparing natural numbers within 10,000 | Versioned taxonomy and eligible mission options |
| Presentation: what does the learner see? | Two quantities separated by a blank | Structured prompt, layout and translated labels |
| Interaction: how does the learner provide the answer? | Choose `<`, `=`, or `>` | Shared multiple-choice control |

A new difficulty level, number range, or step size should normally be data.
A new meaning or grading rule needs an exercise type. A new way to enter an
answer needs an interaction only if an existing one cannot express it. A new
visual representation does not imply a new input: a bar chart and a column
sum can both ask for one number. Keep method and layout when they change what
is being assessed: an inline sum and a written column sum are not interchangeable.

## Add grades without copying exercise families

Treat grade as curriculum context, not part of an exercise kind. Extend the
reviewed [taxonomy](07-curriculum-taxonomy.md) with versioned grade profiles
that reference stable skills. Each profile selects targets, prerequisites,
permitted methods, parameter bounds and age-appropriate language resources.
Keep grade separate from difficulty: a learner may need an earlier prerequisite
in one skill while working at grade level in another.

For example, two profiles could allow `compare_natural.v1` up to 100 and
10,000 respectively (illustrative bounds). Both use the same worksheet
recognizer, exact grader and controls. The teacher gets only eligible options;
publication independently checks the selected bounds and readability rules,
including for fallback items. Missing language resources must not silently
default to Grade 4. A genuinely new concept such as comparing signed numbers
needs verified support before a profile can reference it.

Keep the profile revision and assessed skill, method and range with the
evidence. Changing grade must neither erase prior work nor imply mastery of
a wider range. Use explicit curriculum mappings for transfer. Recheck prepared
missions when the active profile changes; replay past attempts under their
original contracts.

## Extension contract

Use one reviewed, static catalog keyed by `(kind, version)`, with a separate
mapping from curriculum targets to permitted kinds, methods and bounds. Many
skills can share a kind; one skill can have several kinds. Do not treat the
catalog as proof of curriculum coverage. Compare it with the independently
reviewed [M2 target list](16-m2-mathematics.md#coverage-test-required-for-m2-exit).

Each entry binds matching typed functions and schemas. A handler receives
only its own validated variant. Keep pure math in the deterministic core,
model adapters in `services/llm/`, and orchestration in services. Colocation
means grouping by family **within** these boundaries.

| Contract | What a new family supplies |
| --- | --- |
| Task | Keyless spec, valid bounds, method, stable task identity and a separate skill signature for scheduling and history |
| Worksheet | Evidence schema and conversion to a spec plus observed response; explicit unsupported and uncertain cases |
| Practice | Seeded variants, admissible parameter bands and verified fallback; optional model draft schema and misconception features |
| Verification | Independent exact key derivation, admissibility checks and structured public prompt; never trust a generator's solution |
| Answer | Typed normalization, acceptance rule, error codes, translated hint and reveal references, and replay cases |

For example, `compare_natural.v1` takes `{left: 8764, right: 8647}`. The
worksheet adapter may additionally observe `<`, `=`, `>` or an unreadable
mark. The practice prompt shows the two numbers and offers all three choices.
The verifier derives `>` privately. Reversing the operands changes the task;
switching the UI language does not. A submitted `<` is a wrong answer.
An unrecognized choice in a decoded answer submission also counts as wrong;
an undecodable request does not submit an answer. No worksheet answer,
private key or future feedback belongs in the practice prompt.

`neighbouring_multiples.v1` keeps the printed target and step (100 or 1000)
in its task, source, and history. Worksheet evidence keeps each written value
in its original position, including blanks and swaps. Practice sends both
whole numbers together, lower first on the wire regardless of edit order.
The frozen key and canonical submission use `lower|upper`; malformed or
incomplete pairs never consume an attempt. Both step sizes use the existing
A9 review bucket without treating their practice evidence as interchangeable.

**Capabilities are explicit.** Distinguish extraction, template practice,
model drafting and historical replay. A missing model adapter means use the
verified template for that kind, not an unrelated arithmetic task. Only offer
new practice where the full publication and client contract is available.
Disabling a kind for new work must preserve its frozen decoder and grader.
Unknown versions must never silently use the latest handler.

## One path through the app

1. **Extract.** The parser emits a closed, discriminated union of observed
   worksheet items. Each variant contains the printed task, the student's
   observed response, and its evidence and legibility. The extraction does
   not contain an answer key. Unsupported or uncertain rows stay visible as
   review issues, without becoming confirmable exercises. A supported row on
   a mixed page can still be confirmed individually. At scale, identify
   candidate task families per section, then supply only the relevant narrow
   schemas to the model. Include an explicit unsupported outcome at both
   steps. Never force a choice among arithmetic operations. Preserve the
   source row and reject conflicting interpretations rather than double count.
2. **Confirm.** The parent review displays what the parser saw using the same
   validated task and answer shapes as practice. The server independently
   calculates the expected answer and compares it with the observed response.
   The receipt preserves the kind, version, curriculum reference, and result.
3. **Plan and generate.** Fresh and Reinforcement keep their existing eligible
   receipts and quotas. Offer the teacher only supported types and approved
   parameters for each skill. Templates and model drafts both produce the
   same keyless exercise specification; every candidate uses the same
   verification gate. Give each new type a template fallback before enabling
   model generation for it.
4. **Verify and freeze.** The type's deterministic handler checks taxonomy
   constraints, derives the exact key, and returns a structured presentation.
   Use the existing SymPy verification boundary where math is involved.
   Neither a model nor a reviewer supplies or replaces the authoritative key.
   Keep the exercise version, verification version, and answer contract on the
   frozen item so historical attempts and disputes remain reproducible.
5. **Present and grade.** The frontend chooses a shared interaction from the
   validated API payload. The current mission machine still owns attempts,
   feedback, and progression. The backend parses and grades the submitted
   representation using the frozen contract selected by exercise ID, never
   a client-selected grader. FSRS and rewards consume the resulting verdict
   through their existing interfaces.

## Keep adding a type local

Use explicit, statically typed variants at the boundaries and one explicit
backend dispatch point for exact verification and grading. Keep the public
API typed through OpenAPI and generated client types. Check that the variants
and catalog agree at build time.
Avoid a generic parameter dictionary, runtime plugin discovery, and separate
operation switches in the worksheet, mission, and grading services. The same
dispatch must be used by worksheet confirmation, publication, and
re-adjudication. Schemas describe the data; handlers implement the rules.

Compose validated prompts (numbers, expressions, tables, diagrams) with the
[F-013 inputs](02-feature-map.md): multiple choice, numeric, fraction and
value-with-unit. Relation buttons specialize multiple choice. Neighbor pairs
and place-value cells can use labeled numeric fields. Follow the
[staged-answer contract](15-staged-answers.md) for dependent fields, retries,
resume and one submission per phase. A table of independent cells need not
force a staged entry order. Never interpret model-generated UI or rules.

Before calling this extensible, remove direct arithmetic dependencies from
these shared paths:

- **Teacher and planner:** pass eligible skill signatures, receipt references,
  bounds and optional validated error features. Do not branch on operands or
  infer all errors from numeric strings. Use the family's task identity for
  deduplication and its skill signature for targeting, not one key for both.
- **Prepared batches and history:** persist tagged specs, validate the active
  contract and recipe again on publication, invalidate stale preparations
  after a catalog change, and decode legacy arithmetic explicitly. Historical
  replay uses frozen grading and layout versions, not current generation rules.
- **Runner and attempts:** dispatch only on supported presentation and input
  shapes. Preserve server-side validation, idempotency, exact replay and the
  existing statechart. A new interaction with genuinely new transitions, such
  as freehand construction, needs a separate design.

To add a type, register the backend contract and handler, map it to its
curriculum skill, add extraction and parent-review examples, and reuse or add
the frontend interaction. Verify a correct and incorrect answer, generation
boundaries, parser abstention, and receipt-to-mission round trip. Add a check
that a declared supported type has verification, fallback, and a frontend
presentation. Use the existing golden flow to prove integration.

## How to prove extension stays cheap

**New grade:** add a second synthetic grade profile for an existing family
using only curriculum data, reviewed language resources and fixtures. Run
the same worksheet-to-mission flow under both profiles. Prove a task at
the shared boundary works for both, one above the lower limit is blocked
for the narrower profile even on fallback, and switching profiles invalidates
stale preparation while preserving history and replay. No grade-specific
branches should be needed in the teacher, verifier, mission services or UI.

**New exercise family:**
After the first integration, add a second, independent kind using existing
controls (for example, ask whether one natural number is divisible by another
using a nonzero divisor and yes/no choices). Limit its diff to family code and fixtures, a catalog entry, skill
mapping, translated resources and generated contracts. If it needs edits to
mission orchestration, caching, attempt storage, rewards, scheduling or the
runner, the abstraction is incomplete. Separately prove `step=1000` is just
another approved configuration of neighboring multiples.

Exercise every registered family with a shared contract suite: independently
check seeded variants against a reference oracle, produce 12 distinct eligible
items from one confirmed topic, reject malformed answers without consuming a
try, and replay a frozen answer after changing the active template. Include
mixed-family missions, old receipts, prepared-batch invalidation, disabled
kinds, unsupported worksheet sections, and public-payload key-leak checks.
Run model evaluations per family and on mixed pages; report unsupported rows
misclassified as supported even when the page is marked incomplete.

## Rollout

The #149 legacy slice binds the existing typed arithmetic draft to the
internal `arithmetic` v1 contract. Template, model-drafted and prepared
practice use its SymPy publication gate. Worksheet preview and confirmation
use its separate review path: they compare the normalized observation with
an independently derived answer without adopting practice publication bounds.
Attempts and disputes use the same frozen rule bindings: submissions
normalize raw input, disputes grade the stored canonical answer against the
saved key, and submission retries return the stored verdict. This changes
neither the API nor the stored shapes. Receipt objects and lists, prepared
drafts, and the existing answer-rule versions remain readable.

The comparison slice adds a versioned Grade 4 profile and the first tagged
public and stored variant without rewriting the legacy arithmetic records.
The broader catalog and teacher refactor are separate work.

Use the comparison slice to introduce the first new tagged exercise format.
Only generalize the planner and runner interfaces where that slice needs
them; use divisibility and a second synthetic grade profile to test reuse.
Do not require a curriculum, storage or UI migration just to land the legacy
adapter.

1. **Protect existing behavior.** Wrap legacy arithmetic first. Preserve
   [M2's A3 staged division milestone](16-m2-mathematics.md#implementation-order-and-definition-of-done)
   as the first proof of dependent numeric fields. The following order is
   for Example 1, not a change to the M2 milestone.
2. **Compare natural numbers.** The first new family should accept
   `8764 ? 8647`, compute `>` exactly, and show three symbol controls. Prove a
   mixed worksheet can retain a supported row without promoting the others.
   Keep legacy arithmetic readable through an adapter and run the existing
   arithmetic, resume, and dispute proofs. Avoid a bulk rewrite of receipts
   or frozen exercises.
3. **Neighboring multiples.** Reuse one type with `step = 100` or `1000`
   and two labeled numeric fields. Decide the exact-multiple convention
   explicitly before enabling it, and test the zero and upper-range edges.
4. **Number words and place value.** Start with number words to a numeric
   answer, using deterministic parsing or canonical generation for approved
   German number-word forms. Add the grid as structured cells, with an explicit
   convention for blank places versus zero and for worksheets that ask for
   both the table and the whole numeral.

Use synthetic fixtures and a reviewed local holdout of genuinely different
layouts. Track correct extraction, hallucinated supported rows, abstentions,
and false-complete pages per type. Unknown variants must fail closed, and
disabling a type stops new publication without invalidating frozen exercises.
The decisions linked above define the first comparison release. This design
does not activate additional exercise types or grade profiles.
