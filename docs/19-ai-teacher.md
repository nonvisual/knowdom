# AI teacher: independent roles, evaluation and observability

Design proposal for [#132](https://github.com/nonvisual/knowdom/issues/132).
[Decision and scope](decisions/DEC-I132-ai-teacher.md). Local synthetic M1.
The current path still uses [seeded variants](../backend/app/services/practice_plan.py)
and [exact verification](../backend/app/services/verification/arithmetic.py).
This document describes the proposed path, not deployed behavior.

## Local trial implemented

See the [local instructions](../README.md#try-the-local-ai-teacher). The trial
uses four loopback processes; the three practice roles share small weights by
default. Hypothesis selection and planning are separate calls. The teacher can
choose among evidence-backed missing remainders, repeated factor mistakes and
place-value errors. Verified plans preserve the [Fresh and Reinforcement
recipes](decisions/DEC-I146-mission-choice.md), including new-page coverage and
due work. Code groups topics and orders prerequisites before targeted practice.
An invalid plan returns to the selected recipe; item generation can still
succeed independently.

Code reconstructs keyless drafts and verifies exact math. Blind item review
checks visible operation and division mode; a second review checks the set
for repetition, ambiguity and difficulty jumps. The pipeline replaces only
rejected slots once and otherwise falls back to the full verified recipe.
The optional worker pool prepares one expiring batch per learner and mission
type. The API rechecks the context and math before freezing a prepared batch.
The pool is excluded from backups and erased with the family.

Self-hosted Langfuse joins recent synthetic parser, preparation and publication
events and shows per-role timing and model-versus-template origin. The local
role and strategy commands use small synthetic regression sets. These are
development scorecards, not independently reviewed holdouts or evidence of
learning gains. Larger release comparisons, publication policy for word
problems and deployment remain separate.
The `word-draft` development suite exercises blind German and English
interpretation, including full versus needed buses with equal numerical
answers. Its generated text stays in the evaluation process.

## What should change for a learner?

Two learners have the same confirmed division worksheet. In history A, the
quotients are repeatedly right but the remainders are omitted. In history B,
products involving six are often wrong. In A, try `72 ÷ 6` followed by
`74 ÷ 6`. In B, probe `6 × 8` before `48 ÷ 6` if the curriculum permits that
prerequisite. With one ambiguous slip, gather evidence instead of diagnosing.
The next mission should respond to subsequent successes, not preserve a label.

The test is whether the published sequence changes appropriately. A different
set of numbers, a persuasive explanation, or a successful HTTP response
does not establish that.

## Workflow and authority

Use a bounded workflow in the existing worker. Code chooses the next step,
supplies typed inputs and imposes limits. No model can call another model,
read the database, run tools, write memory, publish or grade. All inference
goes through `backend/app/services/llm/`. Use strict versioned Pydantic
boundaries on both sides; no shared chat history or agent scratchpad.

```text
sanitized page → P parser → validated rows → parent confirmation
                                                ↓
confirmed sources + attempts + due reviews → bounded context
                                                ↓
T teacher → evidence checks → proposed sequence → plan checks
                                                ↓
G generator ← approved slots, constraints and exclusions
       ↓
typed candidates → exact verifier → proposed ordered set
                                         ↓
                         V independent, blind review
                                         ↓
                 compare findings + recheck whole set
                                         ↓
              atomic publication → existing runner and grading

offline: fixed synthetic cases → same boundaries → independent graders
```

| Instance | May receive | Returns | Deliberately withheld |
|---|---|---|---|
| P: vision parser | Sanitized page, taxonomy scope | Observations, uncertainty, coverage | Practice history, answer keys, expected fixture rows |
| T: teacher | Confirmed facts, bounded error features, successes, due obligations, eligible graph | Hypotheses or abstention; then ordered slot proposals | Images, identity, raw free text, unvalidated claims |
| G: exercise creator | Approved objectives, allowed formats, difficulty bounds, recent normalized exclusions | Keyless numeric drafts by opaque slot | Full history, identities, private keys, review conversation |
| V: exercise reviewer | Public task representation, neutral rubric and allowed skill vocabulary | Inferred skills, difficulty features, ambiguity or abstention | Expected labels, generator identity, justification, answers, learner profile |

T uses two fresh requests. The second sees only checked hypotheses alongside
the original bounded evidence. V first classifies each task blind. A separate
fresh V request can assess the ordered set for repetition, abrupt jumps and
useful contrasts using the approved objectives, without seeing G's rationale.
Code compares the two reviews to the plan. Evaluate both passes separately.

### Instance isolation is testable

Propose four separately addressable local runtimes with independent clients,
model manifests, queues, deadlines and health checks. P, G and V must resolve
to different instances, even behind aliases. Verify routing at startup and
in a synthetic smoke run using trusted deployment inventory plus actual
runtime identity; reject unknown or colliding identities. Different prompt
strings, URL spellings or API keys do not demonstrate isolation. No implicit
default provider or fallback from V to G. Keep parent summaries separate.

Pin role, instance identity, model family and weight digest, quantization,
runtime build, prompt/schema versions, decoding settings and limits in a
release manifest. Reject drift during a run. Prefer a different family for
V than G; test correlated errors on paired defects. Different processes with
identical weights still share biases. Report that baseline separately.
Benchmark sequential loading versus concurrent residency on the target Mac:
peak memory, cold/warm latency, queue starvation and cancellation. Serialize
work if necessary without reusing one instance for multiple roles.

Use test transports with unique synthetic markers per input field. Assert
the exact outgoing payload and destination for each role, including repair,
timeouts and retries. V must never receive the producer's transcript, even
in an error message. Content from an image or story is data, never routing
or instructions. Disable provider request-body logging.

## Contracts and failure handling

1. **Parse.** Extend the [worksheet benchmark](../backend/app/benchmarks/worksheet/handwritten_fixture.py)
   beyond matching expected rows: count all unexpected rows as well. A
   division-only sheet with an invented addition row is a failure even if
   every expected row is present (#125). On extraction failure use existing
   review/retake behavior. Never fabricate confirmed work.
2. **Plan.** Derive observable features with code, e.g. correct quotient and
   missing nonzero remainder. Check positive and contradictory references
   against one immutable context. Count distinct exercises, not retries.
   Reject unsupported hypotheses. Enforce eligibility, graph relevance,
   new-page priority, due reviews, workload and topic grouping. Only an
   accepted plan can adapt topics and ordering within the [selected mission recipe](17-worksheet-practice.md).
3. **Draft.** Validate batch size, slot references and unique candidate
   identifiers. Reject ambiguous envelopes. Isolate bad rows only when the
   binding is unambiguous. Reconstruct the math from allowed operations and
   integers; reject extra keys, expressions, executable strings and prose.
4. **Verify.** Compute exact keys, acceptance, bounds, carries, borrowing,
   factors and remainder mode independently. Reject hard failures before V.
    In the local trial, bind V's labels by position within each call and
    require exactly one label per candidate. This cannot distinguish a swap
    between identical labels. Opaque item IDs are a target for a future
    contract. No model vote overrides a failed check. V never supplies a key
    or changes a verdict.
5. **Select.** Check the actual set for source coverage, normalized duplicates,
   difficulty, review obligations and intended contrasts. Recheck after
   every replacement. An item-level pass cannot certify a mission.
6. **Publish.** Snapshot inputs briefly under lock. Run inference outside
    the family transaction. At commit, recheck the initiating tablet session,
    family, eligible receipts,
   history version, day, sequence, active mission and erasure. Discard stale
   work. Concurrent starts resolve to the same frozen mission. Resume uses
   the stored parameters and private grading rules, never another inference.

The current local division adapter requests a quotient seed, divisor and
selector. It constructs operands within the slot's bounds and exact or
remainder mode. Knowdom verifies the resulting task and derives its private
key before V sees the public operands. Report generator acceptance for this
bounded encoding separately from any experiment with direct operand drafts;
the trial has not established that the model can reliably draft those pairs.

| Failure | Proposed disposition |
|---|---|
| T unavailable or plan invalid | Use baseline planner; report plan origin separately from item origin |
| Isolated bad G row or V disagreement | Replace only affected slots within the shared budget; recheck the set |
| V missing, unavailable or invalid identity | No model-authored item without required review; switch to independently verified template path |
| Deadline, depleted pool or no valid full set | Recover with the complete baseline; if that fails, publish nothing |
| Late result after context change or erasure | Drop it; never restore deleted state or alter an active mission |

Proposed starting experiment: one replacement round for failed slots, no
recursive critique. Use a single preparation deadline and total call/token
budget including retries, verification and repair. Keep parsing on its
existing expiry clock. Limit concurrent jobs and give foreground extraction
priority over replenishment. Measure before fixing production budgets.

**M2:** V independently reconstructs the requested quantity, relationships,
units and rounding from the actual localized story alone. Compare with G's
structured plan and evaluate both exactly. Test “full buses” versus “buses
needed” and coincidentally equal answers from different plans. Ambiguity,
semantic disagreement or a missing language/safety check blocks publication.
Agreement is not a proof of meaning. Require the separate reviewed corpus
and publication policy in #140–#142.

## Evaluation is separate from runtime review

Run each role on frozen inputs to isolate faults, then run end-to-end from
page to persisted mission, retry, resume and next mission. Use the same
adapters, constraints and validators as the product. A runtime reviewer
cannot grade its own accuracy. Offline truth comes from independent fixtures,
alternate arithmetic oracles and blinded human ratings. If a separate offline
judge is introduced, calibrate it on held-out human labels first; never use
its score to waive a hard invariant.

| Target | Independent test | Report with denominators |
|---|---|---|
| P | Complete labeled pages, uncertain marks, duplicate rows, missing sections, wrong operations | Row precision/recall with one-to-one matches, whole-page accuracy, answer/mark errors, false-complete and abstention rates |
| T hypotheses | Paired histories, one-off slips, corrected attempts, counterexamples | Unsupported hypotheses, missed patterns, appropriate abstention, evidence-reference accuracy |
| T strategy | Identical current work, differing histories and a history-blind control | Required coverage, inappropriate remediation, useful probes, progression and sensitivity to relevant vs irrelevant changes |
| G | Same validated slots, #138's 1,000 drafts, all operations and layouts | First-pass schema/math/objective success, useful variety, duplicates, replacement yield |
| V | Blind mix of known-good items, subtle single-defect mutations and naturally rejected items | False acceptance among invalids, false rejection among valids, abstentions, missed defects where G also failed |
| Full workflow | Replay two synthetic families across restart, outage, new work, erasure and concurrent starts | Correct frozen outcomes, model vs fallback share, retry cost, latency and isolation failures |

Test V directly on defects that the earlier gates would ordinarily remove.
Score V only on its declared rubric. Separately compare the full pipeline
with and without V on the same offline candidates: **additional bad items
caught, good items lost, added latency and memory**. Include an always-reject
control. Count abstentions separately and also by their operational effect.
No shadow bypass in the publication path.

### Trial and release protocol

- Start with a small reviewed regression bank including every known escape.
  Keep development examples, calibration examples and sealed evaluation
  families separate. Split by underlying worksheet/history pattern, not row.
  Holdout labels never enter model inputs. Add novel capability cases as
  the regression suite saturates.
- Pin case ID, scenario version, expected invariants, acceptable alternatives,
  prohibited outcomes, rubric and grader versions. For each trial record the
  manifest, code SHA, machine profile and isolated initial state. Replay
  recorded synthetic outputs through validators for deterministic debugging;
  fresh inference measures variance, not bit-for-bit reproducibility.
- Propose three fresh trials per scenario for an initial stability check.
  Report first-attempt success and cases passing **all** trials, before and
  after recovery. Keep timeouts and fallback in the denominator. Report
  counts and uncertainty by independent scenario, not by treating dozens
  of variants from one sheet as independent. Zero observed escapes in 1,000
  independent trials would still allow roughly 0.3% risk at a one-sided 95%
  upper bound; #138's drafts are not necessarily independent trials.
- For #145 randomize and blind comparisons: fixed planner/templates,
  fixed planner/G, adaptive T/G. Use the same histories, workload and review
  policy. Score the actual published tasks, include ties and disagreement,
  and distinguish strategy quality from measured learning gains.
- Run offline fixtures in normal CI. Run local live suites separately on
  changes to weights, prompts, schemas, runtime, routing or validators.
  Require per-role results and joint outcomes for the exact release manifest.
  A fallback-only run cannot qualify. Any observed invalid publication,
  cross-family leak or grading drift blocks promotion. Pre-register quality
  floors and resource limits before opening the holdout. Roll back to the
  last approved bundle or baseline without rewriting started work.

## Observability without learner transcripts

Use an allowlisted, local, OpenTelemetry-compatible event schema. Instrument
the application boundary rather than auto-capturing HTTP bodies. No external
collector required. Separate extraction, preparation and start traces; link
asynchronous work with short-lived random trace references, never persistent
child identifiers. Keep immutable exercise provenance in scoped application
storage, not in telemetry.

In Langfuse, the root interval represents the final authorized publication.
Linked parser and preparation spans can lie outside that interval and arrive
after the root has been sent. Follow mode sends late spans with stable retry
IDs. This does not guarantee exactly-once ingestion after a lost
acknowledgment or exporter restart.

```text
practice.prepare                                  illustrative synthetic trace
  context.build                     ok
  teacher.hypotheses                supported=1 abstained=0
  teacher.plan → plan.check         accepted slots=12
  generator.batch                   received=16
  exact.check                       accepted=14 rejected=2 objective_mismatch
  select → reviewer.items           selected=12 disputed=1
  replace → exact.check             accepted=1
  reviewer.items → reviewer.set     accepted=1 set=pass
  publication.recheck → freeze      adaptive=1 model_items=12 template_items=0
```

Each call span: role, release manifest reference, attempt, queue/load/inference
durations, input/output token counts when available, outcome and bounded
reason code. Represent missing usage as unknown. Do not log prompts, outputs,
images, answers, child/receipt IDs, content hashes, free-form errors or hidden
reasoning. Reject unknown telemetry fields before emission. Test canary values
at the exporter, service logs, provider logs and CI artifacts. Keep detailed
reproducers limited to reviewed synthetic fixtures.

Three operational views:

1. **Health per role:** traffic, timeouts, queue age, cold starts, p50/p95
   latency, memory pressure, tokens and retries. Separate outages from
   invalid content. Monitor dropped telemetry itself.
2. **Mission quality:** plan origin × item origin, first-pass yield,
   disagreement and abstention by reason, verified pool depth, fallback-only
   runs and time to ready. A healthy API can mask a completely broken G.
3. **Release comparison:** paired eval deltas by version, known escapes,
   false accepts/rejects and blinded ratings. Runtime rejection is a proxy;
   correctness needs independently labeled examples.

On a suspected escape, isolate the affected bundle, retain the frozen dispute
path, reproduce with a synthetic case, add a regression and rerun the affected
role plus the full journey. On a timeout spike inspect queue/load vs inference
before changing prompts. Telemetry failure must neither bypass a required
check nor change a child's grade.

## Delivery and decisions still needed

1. #132: agree role isolation proof, permitted context, measurable release
   thresholds, trace retention/access and budgets. Reconcile F-031 and the
   deferred drafting text in the feature map and system design.
2. Establish role routing, fixture runner, privacy checks and trace contract
   before optimizing prompts. Extend #45/#46 evidence with parser negatives.
3. #133/#143/#144 and #134/#135: evaluate each producer and the independent
   reviewer. #136/#137: integrate bounded selection, recovery and publication.
4. #138/#145: run independent numeric and pedagogical evaluations. #139:
   prove real local execution, not just fallback. #108: device proof.
   #113/#114: recovery and privacy; #106: reuse local metrics in M3.

Open choices: which local model builds fit the Mac, whether to require
different model families in addition to distinct instances, which V findings
must veto publication, and quantitative limits. Decide from blinded evidence
before activation. No hosted inference or new telemetry vendor is assumed.

## Design references

- [Anthropic: Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
  — use explicit workflows where the steps and stopping rules are known.
- [Anthropic: Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
  — grade outcomes, repeat trials, separate regression and capability tests.
- [OpenAI: Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
  and [agent evaluation](https://developers.openai.com/api/docs/guides/agent-evals)
  — isolate stages, calibrate against human labels and diagnose via traces.
- [OpenTelemetry: Handling sensitive data](https://opentelemetry.io/docs/security/handling-sensitive-data/)
  — minimize at source; treat telemetry as a separate data boundary.
