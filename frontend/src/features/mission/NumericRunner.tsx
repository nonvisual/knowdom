import { useMachine } from "@xstate/react";
import { useId, type ComponentProps, type FormEvent, type RefCallback } from "react";
import type { SnapshotFrom } from "xstate";

import type { Forecast, Valley, ValleySite } from "../../api/valley";
import type { DailyHelp, NumericPrompt } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatFact, formatMathNumber, formatNeighbourPair, formatMissingAddend, neighbourPrompt, signs } from "../../shared/mathNotation";
import { focusScreen } from "../../shared/ui/focusScreen";
import { useActiveTime } from "./activeTime";
import { MissionCompletion, type CompletionArtwork } from "./MissionCompletion";
import { NumberGuide } from "./NumberGuide";
import { canDeferTopic, numericRunner } from "./numericRunnerMachine";
import { SingleChoice } from "./SingleChoice";
import { SplitControls, SplitQuestion, SplitSolution } from "./SplitDivision";
import { resolvedSplit, splitLayout } from "./splitWorking";
import { VerdictReport } from "./VerdictReport";
import "./NumericRunner.css";

type RunnerState = SnapshotFrom<typeof numericRunner>;

function invalidAnswerMessage(state: RunnerState, locale: Locale) {
  const task = state.context.pending?.prompt.parameters;
  if (task?.kind === "neighbouring_multiples") return t(locale, "neighbours.invalid");
  if (task && task.kind === undefined && task.layout === splitLayout) return t(locale, "split.invalid");
  return t(locale, "runner.invalid");
}

function FeedbackAnswer({ state }: { state: RunnerState }) {
  const { pending, verdict, daily } = state.context;
  const task = pending?.prompt.parameters;
  if (pending && task?.kind === undefined && task?.layout === splitLayout) {
    const answer = resolvedSplit(task, verdict, pending.answer);
    return answer ? <SplitSolution task={task} answer={answer} /> : null;
  }
  const revealed = verdict?.reveal_answer;
  return state.matches("Reveal") && revealed
    ? <> <strong>{formatReveal(revealed, task?.kind, daily)}</strong></> : null;
}

function RunnerFeedback({ state, locale, onContinue, onUnauthorized }: {
  state: RunnerState;
  locale: Locale;
  onContinue: () => void;
  onUnauthorized: () => void;
}) {
  const feedbackMessages = {
    VerdictCorrect: t(locale, "runner.correct"),
    VerdictIncorrect: t(locale, "runner.incorrect"),
    Reveal: t(locale, "runner.reveal"),
    InvalidAnswer: invalidAnswerMessage(state, locale),
  };
  switch (state.value) {
    case "VerdictCorrect":
    case "VerdictIncorrect":
    case "Reveal":
    case "InvalidAnswer": {
      const attempt = state.value !== "InvalidAnswer" && state.context.verdict?.attempt_id;
      return <>
        <div role={state.value === "InvalidAnswer" ? "alert" : "status"} tabIndex={-1} ref={focusScreen}>
          {feedbackMessages[state.value]}
          <FeedbackAnswer state={state} />
        </div>
        <button className="kd-button runner-primary" onClick={onContinue}>{t(locale, "runner.continue")}</button>
        {attempt && <VerdictReport key={attempt} attempt={attempt} mission={state.context.missionId}
          locale={locale} onUnauthorized={onUnauthorized} />}
      </>;
    }
    default:
      return null;
  }
}

function formatReveal(answer: string, kind: NumericPrompt["parameters"]["kind"], daily = false) {
  if (kind === "compare_natural") return answer;
  if (kind === "neighbouring_multiples") return formatNeighbourPair(answer);
  const display = daily ? answer.replace(/R0$/, "") : answer;
  return display.split("R").map((part) => formatMathNumber(Number(part))).join(" R ");
}

function RunnerStatus({ state, locale, onHome, onUnauthorized }: {
  state: RunnerState;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}) {
  switch (state.value) {
    case "MissionBriefing":
    case "HelpPending":
    case "DeferPending":
    case "VerdictPending":
      return <p role="status">{t(locale, "runner.loading")}</p>;
    case "Locked":
      return <button className="kd-button" onClick={onUnauthorized}>{t(locale, "runner.unlockAgain")}</button>;
    case "Unavailable":
      return <>
        <p role="status">{t(locale, "runner.closed")}</p>
        <button className="kd-button" onClick={onHome}>{t(locale, "runner.home")}</button>
      </>;
    default:
      return null;
  }
}

function PracticeCount({ state, locale, total }: { state: RunnerState; locale: Locale; total: number }) {
  const saved = state.context.verdict?.progress ?? state.context.progress;
  const left = saved?.status === "completed" ? 0 : saved?.prompt?.remaining;
  if (left === undefined || left > total) return null;
  const done = total - left;
  return <div className="practice-count">
    <span aria-live="polite">{t(locale, "runner.count")
      .replace("{done}", String(done)).replace("{left}", String(left))}</span>
    <progress max={total} value={done} aria-label={t(locale, "runner.progress")} />
  </div>;
}

function AnswerFields({ withRemainder, locale, description }: {
  withRemainder: boolean; locale: Locale; description: string;
}) {
  if (withRemainder) return (
    <>
      <div className="division-answer">
        <input ref={focusScreen} aria-label={t(locale, "runner.answer")} aria-describedby={description}
          name="answer" required maxLength={6}
          autoComplete="off" inputMode="numeric" enterKeyHint="next" />
        <span aria-hidden="true">{t(locale, "runner.r")}</span>
        <input aria-label={t(locale, "runner.remainder")} name="remainder" required maxLength={5}
          autoComplete="off" inputMode="numeric" />
      </div>
      <small>{t(locale, "runner.noRemainder")}</small>
    </>
  );
  return (
    <label className="kd-field kd-field-label">
      {t(locale, "runner.answer")}
      <input ref={focusScreen} className="kd-text-input" name="answer" aria-describedby={description} required maxLength={32}
        autoComplete="off" inputMode="decimal" />
    </label>
  );
}

function showsOrdinaryReview(prompt: NumericPrompt) {
  return prompt.parameters.kind === undefined && prompt.ordinary_review === true;
}

function Calculation({ prompt, canAnswer, locale, id, reviewLabelId }: {
  prompt: NumericPrompt; canAnswer: boolean; locale: Locale; id: string; reviewLabelId: string;
}) {
  if (prompt.parameters.kind === "compare_natural") {
    const left = formatMathNumber(prompt.parameters.left);
    const right = formatMathNumber(prompt.parameters.right);
    return <div className="numeric-exercise">
      <div className="numeric-calculation" role="img"
        aria-label={t(locale, "runner.comparePrompt").replace("{left}", left).replace("{right}", right)}
        tabIndex={-1} ref={canAnswer ? focusScreen : undefined}>
        {formatComparison(prompt.parameters.left, prompt.parameters.right)}
      </div>
    </div>;
  }
  if (prompt.parameters.kind === "neighbouring_multiples") {
    const text = neighbourPrompt(locale, prompt.parameters.target, prompt.parameters.step);
    return <p className="numeric-calculation" id={id}>{text}</p>;
  }
  const { operation, layout, blank_position } = prompt.parameters;
  const sign = signs[operation];
  const operands = prompt.parameters.operands.map(formatMathNumber);
  const text = blank_position === "result"
    ? operands.join(` ${sign} `) : formatMissingAddend(prompt.parameters.operands, blank_position);
  const ordinaryReview = showsOrdinaryReview(prompt);
  return <div className="numeric-exercise">
    {ordinaryReview && <p className="kd-badge" id={reviewLabelId}>{t(locale, "parent.ordinaryReview")}</p>}
    <div className="numeric-calculation" role="img" aria-label={text} id={id}
      aria-describedby={ordinaryReview ? reviewLabelId : undefined}>
      {layout === "inline" || operation === "division"
        ? text : operands.map((operand, index) => <div key={index} aria-hidden="true">
        {index === operands.length - 1 && <span>{sign}</span>}
        {operand}
      </div>)}
    </div>
  </div>;
}

function AnswerControls({ prompt, curriculum, locale, description, attach, onAnswer }: {
  curriculum: boolean;
  prompt: NumericPrompt; locale: Locale; description: string;
  attach: RefCallback<HTMLElement>; onAnswer: (answer: string) => void;
}) {
  const { parameters } = prompt;
  if (parameters.kind === "compare_natural") return <SingleChoice
    choices={parameters.interaction.choices} label={t(locale, "runner.chooseSign")}
    labels={{ "<": t(locale, "runner.less"), "=": t(locale, "runner.equal"), ">": t(locale, "runner.greater") }}
    onChoose={onAnswer} attach={attach} />;
  const neighbours = parameters.kind === "neighbouring_multiples";
  const division = !neighbours && parameters.operation === "division";

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const answer = data.get("answer");
    if (typeof answer === "string" && answer.trim()) {
      if (neighbours) onAnswer(`${answer}|${data.get("upper")}`);
      else if (division) onAnswer(`${answer}R${curriculum ? "0" : data.get("remainder")}`);
      else onAnswer(answer);
    }
  }

  return <form ref={attach} className="kd-form-stack" onSubmit={submit}>
    {neighbours ? <NeighbourFields target={parameters.target} locale={locale} description={description} />
      : <AnswerFields withRemainder={division && !curriculum} locale={locale} description={description} />}
    <button className="kd-button runner-primary" type="submit">{t(locale, "runner.submit")}</button>
  </form>;
}

function NeighbourFields({ target, locale, description }: { target: number; locale: Locale; description: string }) {
  return <div className="neighbour-answer">
    <label className="kd-field kd-field-label">
      {t(locale, "neighbours.lower")}
      <input ref={focusScreen} className="kd-text-input" name="answer" aria-describedby={description}
        required pattern="[0-9]{1,5}"
        autoComplete="off" inputMode="numeric" />
    </label>
    <span className="neighbour-target" aria-hidden="true">{formatMathNumber(target)}</span>
    <label className="kd-field kd-field-label">
      {t(locale, "neighbours.upper")}
      <input className="kd-text-input" name="upper" aria-describedby={description} required pattern="[0-9]{1,5}"
        autoComplete="off" inputMode="numeric" />
    </label>
  </div>;
}

function retryHint(parameters: NumericPrompt["parameters"], locale: Locale, curriculum: boolean) {
  if (parameters.kind === "compare_natural") return t(locale, "runner.compareHint");
  if (parameters.kind === "neighbouring_multiples") return t(locale, "neighbours.hint");
  if (parameters.blank_position !== "result") return t(locale, "runner.missingAddend");
  if (curriculum && parameters.operation === "addition") return t(locale, "coach.addHint");
  if (curriculum && parameters.operation === "subtraction") return t(locale, "coach.subtractHint");
  return {
    addition: t(locale, "runner.hint"), subtraction: t(locale, "runner.subtract"),
    multiplication: t(locale, "runner.multiply"), division: curriculum ? t(locale, "daily.divide") : t(locale, "runner.divide"),
  }[parameters.operation];
}

function showsCompletion(state: RunnerState) {
  return state.matches("RewardMoment") || state.matches("MissionComplete");
}

function recoveryMessage(locale: Locale, stage: NumericPrompt["recovery_stage"]) {
  switch (stage) {
    case "guided": return t(locale, "daily.recoveryGuided");
    case "fresh": return t(locale, "daily.recoveryFresh");
    case "familiar": return t(locale, "daily.recoveryFamiliar");
    default: return null;
  }
}

function CoachingSupport({ locale, prompt, support }: {
  locale: Locale; prompt: NumericPrompt; support: DailyHelp | null | undefined;
}) {
  const division = !prompt.parameters.kind && prompt.parameters.operation === "division";
  return <>
    {prompt.recovery_stage && <p>{recoveryMessage(locale, prompt.recovery_stage)}</p>}
    {support && <div className="kid-mission-resume" role="status" tabIndex={-1}
      ref={support === prompt.guidance ? undefined : focusScreen}>
      {support.guide ? <NumberGuide guide={support.guide} locale={locale} /> : <>
        <strong>{support.kind === "hint" ? t(locale, "daily.hint") : t(locale, "daily.example")}</strong>
        {support.facts.slice(0, 2).map((fact, i) => <div key={i}>{formatFact(fact)}</div>)}
        {support.kind === "example" ? <>
          <p>{division ? t(locale, "daily.groups") : t(locale, "daily.combine")}</p>
          <strong>{formatFact(support.facts[2])}</strong>
          <p>{t(locale, "daily.finish")}</p>
        </> : <p>{division ? t(locale, "daily.divide") : t(locale, "daily.multiply")}</p>}
      </>}
    </div>}
  </>;
}

function CoachingActions({ locale, prompt, support, ask }: {
  locale: Locale; prompt: NumericPrompt; support: DailyHelp | null | undefined;
  ask: (kind: DailyHelp["kind"]) => void;
}) {
  return <>
    {!support && <button className="kd-button runner-secondary" onClick={() => ask(prompt.assistance ?? "hint")}>
      {prompt.assistance === "example" ? t(locale, "daily.show") : t(locale, "daily.ask")}
    </button>}
    {support?.kind === "hint" && <button className="kd-button runner-secondary" onClick={() => ask("example")}>
      {t(locale, "daily.show")}
    </button>}
  </>;
}

function RunnerError({ state, locale, retry, reload }: {
  state: RunnerState; locale: Locale; retry: () => void; reload: () => void;
}) {
  const loadFailed = state.matches("LoadFailed");
  if (!(loadFailed || state.matches("SubmitFailed") || state.matches("HelpFailed") || state.matches("DeferFailed"))) return null;
  return <>
    <p role="alert">{t(locale, "runner.error")}</p>
    {!loadFailed && <button className="kd-button" onClick={retry}>{t(locale, "runner.retryRequest")}</button>}
    {!(state.matches("SubmitFailed") && state.context.split) &&
      <button className={loadFailed ? "kd-button" : "kd-button runner-secondary"} onClick={reload}>
        {t(locale, "runner.reload")}
      </button>}
  </>;
}

function awaitingHelp(state: RunnerState) {
  return state.matches("HelpPending") || state.matches("HelpFailed");
}

function TopicPauseAction({ state, locale, defer }: { state: RunnerState; locale: Locale; defer: () => void }) {
  if (!state.matches("ExercisePrompt") || !canDeferTopic(state.context)) return null;
  return <button className="kd-button runner-secondary" type="button" onClick={defer}>{t(locale, "daily.deferTopic")}</button>;
}

function RunnerPrompt({ state, prompt, promptKey, curriculum, locale, attach, answer, ask, pause, defer, splitActions }: {
  state: RunnerState; prompt: NumericPrompt; promptKey: string; curriculum: boolean; locale: Locale;
  attach: RefCallback<HTMLElement>;
  answer: (value: string) => void; ask: (kind: DailyHelp["kind"]) => void; pause: () => void; defer: () => void;
  splitActions: Pick<ComponentProps<typeof SplitControls>, "change" | "edit" | "confirm" | "submit">;
}) {
  const promptId = useId();
  const hintId = `${promptId}-hint`;
  const reviewLabelId = `${promptId}-review`;
  const retrying = state.matches("RetryWithHint");
  const canAnswer = state.matches("ExercisePrompt") || retrying;
  const task = prompt.parameters;
  const pauseActions = <>
    <button className="kd-button runner-secondary" type="button" onClick={pause}>{t(locale, "daily.pause")}</button>
    <TopicPauseAction state={state} locale={locale} defer={defer} />
  </>;
  if (task.kind === undefined && task.layout === splitLayout) {
    if (state.matches("VerdictCorrect") || state.matches("Reveal")) return null;
    return <>
      <SplitQuestion task={task} locale={locale} />
      {canAnswer && state.context.split &&
        <SplitControls key={promptKey} task={task} locale={locale} working={state.context.split}
          retry={prompt.split_retry} attach={attach} {...splitActions}>
          {pauseActions}
        </SplitControls>}
    </>;
  }
  const support = state.context.support ?? prompt.guidance;
  const description = [promptId, retrying && hintId, showsOrdinaryReview(prompt) && reviewLabelId]
    .filter(Boolean).join(" ");
  return <>
    {canAnswer && state.context.topicDeferred && <p role="status">{t(locale, "daily.topicPaused")}</p>}
    <Calculation key={`calculation:${promptKey}`} prompt={prompt} canAnswer={canAnswer}
      locale={locale} id={promptId} reviewLabelId={reviewLabelId} />
    {retrying && <p id={hintId}>{retryHint(prompt.parameters, locale, curriculum)}</p>}
    {(canAnswer || awaitingHelp(state)) && <>
      {curriculum && canAnswer && <CoachingSupport locale={locale} prompt={prompt} support={support} />}
      <div inert={!canAnswer}>
        <AnswerControls key={promptKey} prompt={prompt} curriculum={curriculum}
          locale={locale} description={description} attach={attach} onAnswer={answer} />
      </div>
      {canAnswer && <div className="runner-actions">
        {curriculum && <CoachingActions locale={locale} prompt={prompt} support={support} ask={ask} />}
        {pauseActions}
      </div>}
    </>}
  </>;
}

export function NumericRunner({
  missionId, exerciseCount, curriculum, slot, locale, onHome, onComplete, onUnauthorized,
  kingdom, baseline, mainCompleted, onVisitKingdom, artwork,
}: {
  missionId: string;
  exerciseCount: number;
  curriculum: boolean;
  slot: "main" | "side";
  locale: Locale;
  onHome: (reason?: "topic-paused") => void;
  onComplete: () => void;
  onUnauthorized: () => void;
  kingdom?: Valley;
  baseline?: Pick<Valley, "turn" | "wish">;
  mainCompleted?: boolean;
  onVisitKingdom: (site?: ValleySite, outcome?: Forecast) => void;
  artwork: CompletionArtwork;
}) {
  const [state, send] = useMachine(numericRunner.provide({ actions: {
    returnHome: ({ context }) => onHome(context.topicDeferred && context.progress?.status === "expired" ? "topic-paused" : undefined),
    showResult: onComplete,
  } }), {
    input: { missionId, daily: curriculum },
  });
  const { progress, pending } = state.context;
  const prompt = pending?.prompt ?? progress?.prompt;
  const promptKey = `${prompt?.exercise_id}:${prompt?.phase}`;
  const timer = useActiveTime(promptKey);
  const advance = () => send({ type: "CONTINUE" });
  function choose(answer: string) {
    send({ type: "SUBMIT", answer, key: crypto.randomUUID(), activeMs: timer.measure() });
  }

  const count = <PracticeCount state={state} locale={locale} total={exerciseCount} />;
  if (state.matches("KingdomHome")) return null;
  if (showsCompletion(state)) {
    // The runner marks a newly accepted answer even when its award is zero.
    // A replay or a loaded completion can show ready work, but cannot attribute it.
    const newTurnBaseline = state.context.animateReward ? baseline : undefined;
    return <MissionCompletion locale={locale} slot={slot} reward={progress?.reward} celebrate={state.matches("RewardMoment")}
      count={count} onHome={() => onHome()} kingdom={kingdom} baseline={newTurnBaseline} mainCompleted={mainCompleted}
      onVisitKingdom={onVisitKingdom} artwork={artwork} />;
  }

  return (
    <section className="kd-form-stack numeric-runner">
      <header className="runner-heading">
        <h1>{t(locale, "runner.title")}</h1>
        {!curriculum && prompt && !prompt.ordinary_review &&
          <p className="runner-source">{t(locale, "runner.worksheetSource")}</p>}
      </header>
      {count}
      {prompt && <RunnerPrompt state={state} prompt={prompt} promptKey={promptKey} curriculum={curriculum}
        locale={locale} attach={timer.attach} answer={choose} pause={() => send({ type: "PAUSE" })}
        ask={(kind) => send({ type: "HELP", kind, key: crypto.randomUUID() })}
        splitActions={{
          change: (value) => send({ type: "SPLIT_CHANGE", value }),
          edit: (row) => send({ type: "SPLIT_EDIT", row }),
          confirm: () => send({ type: "SPLIT_CONFIRM" }),
          submit: () => send({ type: "SPLIT_SUBMIT", key: crypto.randomUUID(), activeMs: timer.measure() }),
        }}
        defer={() => send({ type: "DEFER", key: crypto.randomUUID() })} />}
      <RunnerFeedback state={state} locale={locale} onContinue={advance} onUnauthorized={onUnauthorized} />
      <RunnerError state={state} locale={locale} retry={() => send({ type: "RETRY_REQUEST" })}
        reload={() => send({ type: "RELOAD" })} />
      <RunnerStatus state={state} locale={locale} onHome={() => onHome()} onUnauthorized={onUnauthorized} />
    </section>
  );
}
