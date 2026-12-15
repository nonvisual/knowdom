import { useMachine } from "@xstate/react";
import { type FormEvent } from "react";
import type { SnapshotFrom } from "xstate";

import type { NumericPrompt } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatMathNumber, signs } from "../../shared/mathNotation";
import { focusScreen } from "../../shared/ui/focusScreen";
import { useActiveTime } from "./activeTime";
import { MissionCompletion } from "./MissionCompletion";
import { numericRunner } from "./numericRunnerMachine";
import { VerdictReport } from "./VerdictReport";
import "./NumericRunner.css";

type RunnerState = SnapshotFrom<typeof numericRunner>;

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
    InvalidAnswer: t(locale, "runner.invalid"),
  };
  switch (state.value) {
    case "VerdictCorrect":
    case "VerdictIncorrect":
    case "Reveal":
    case "InvalidAnswer": {
      const revealed = state.context.verdict?.reveal_answer;
      const attempt = state.value !== "InvalidAnswer" && state.context.verdict?.attempt_id;
      return <>
        <p role={state.value === "InvalidAnswer" ? "alert" : "status"} tabIndex={-1} ref={focusScreen}>
          {feedbackMessages[state.value]}
          {state.value === "Reveal" && revealed && <> <strong>
            {revealed.split("R").map((part) => formatMathNumber(Number(part))).join(" R ")}
          </strong></>}
        </p>
        <button className="kd-button" onClick={onContinue}>{t(locale, "runner.continue")}</button>
        {attempt && <VerdictReport key={attempt} attempt={attempt} mission={state.context.missionId}
          locale={locale} onUnauthorized={onUnauthorized} />}
      </>;
    }
    default:
      return null;
  }
}

function RunnerStatus({ state, locale, onHome, onUnauthorized }: {
  state: RunnerState;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}) {
  switch (state.value) {
    case "MissionBriefing":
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

function PracticeCount({ state, locale }: { state: RunnerState; locale: Locale }) {
  const saved = state.context.verdict?.progress ?? state.context.progress;
  const left = saved?.status === "completed" ? 0 : saved?.prompt?.remaining;
  if (left === undefined) return null;
  const done = 12 - left;
  return <div className="practice-count">
    <span aria-live="polite">{t(locale, "runner.count")
      .replace("{done}", String(done)).replace("{left}", String(left))}</span>
    <progress max={12} value={done} aria-label={t(locale, "runner.progress")} />
  </div>;
}

function AnswerFields({ division, locale }: { division: boolean; locale: Locale }) {
  if (division) return (
    <>
      <div className="division-answer">
        <input aria-label={t(locale, "runner.answer")} name="answer" required maxLength={6}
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
      <input className="kd-text-input" name="answer" required maxLength={32}
        autoComplete="off" inputMode="decimal" />
    </label>
  );
}

function Calculation({ prompt, canAnswer }: { prompt: NumericPrompt; canAnswer: boolean }) {
  const { operation, layout } = prompt.parameters;
  const sign = signs[operation];
  const operands = prompt.parameters.operands.map(formatMathNumber);
  return <div className="numeric-exercise">
    <div className="numeric-calculation" role="img" aria-label={operands.join(` ${sign} `)}
      tabIndex={-1} ref={canAnswer ? focusScreen : undefined}>
      {layout === "inline" || operation === "division"
        ? operands.join(` ${sign} `) : operands.map((operand, index) => <div key={index} aria-hidden="true">
        {index === operands.length - 1 && <span>{sign}</span>}
        {operand}
      </div>)}
    </div>
  </div>;
}

function showsCompletion(state: RunnerState) {
  return state.matches("RewardMoment") || state.matches("MissionComplete") ||
    state.matches("StartingPractice") || state.matches("StartFailed");
}

export function NumericRunner({ missionId, locale, onHome, onUnauthorized }: {
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}) {
  const [state, send] = useMachine(numericRunner.provide({ actions: { returnHome: onHome } }), { input: { missionId } });
  const { progress, pending } = state.context;
  const prompt = pending?.prompt ?? progress?.prompt;
  const promptKey = `${prompt?.exercise_id}:${prompt?.phase}`;
  const timer = useActiveTime(promptKey);
  const canAnswer = state.matches("ExercisePrompt") || state.matches("RetryWithHint");
  const advance = () => send({ type: "CONTINUE" });
  const operation = prompt?.parameters.operation ?? "addition";
  const hints = {
    addition: t(locale, "runner.hint"), subtraction: t(locale, "runner.subtract"),
    multiplication: t(locale, "runner.multiply"), division: t(locale, "runner.divide"),
  };

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const answer = data.get("answer");
    if (typeof answer === "string" && answer.trim()) {
      const value = operation === "division" ? `${answer}R${data.get("remainder")}` : answer;
      send({ type: "SUBMIT", answer: value, key: crypto.randomUUID(), activeMs: timer.measure() });
    }
  }

  const count = <PracticeCount state={state} locale={locale} />;
  if (state.matches("KingdomHome")) return null;
  if (showsCompletion(state)) {
    return <MissionCompletion locale={locale} reward={progress?.reward} celebrate={state.matches("RewardMoment")}
      count={count} onHome={onHome} starting={state.matches("StartingPractice")}
      startFailed={state.matches("StartFailed")} onAgain={() => send({ type: "PRACTISE_AGAIN" })} />;
  }

  return (
    <section className="kd-form-stack numeric-runner">
      <h1>{t(locale, "runner.title")}</h1>
      {count}
      {prompt && <Calculation key={`calculation:${promptKey}`} prompt={prompt} canAnswer={canAnswer} />}
      {state.matches("RetryWithHint") && <p>{hints[operation]}</p>}
      {canAnswer && <form ref={timer.attach} className="kd-form-stack" onSubmit={submit}
        key={promptKey}>
        <AnswerFields division={operation === "division"} locale={locale} />
        <button className="kd-button">{t(locale, "runner.submit")}</button>
      </form>}
      <RunnerFeedback state={state} locale={locale} onContinue={advance} onUnauthorized={onUnauthorized} />
      {(state.matches("LoadFailed") || state.matches("SubmitFailed")) && <>
        <p role="alert">{t(locale, "runner.error")}</p>
        {state.matches("SubmitFailed") && <button className="kd-button"
          onClick={() => send({ type: "RETRY_REQUEST" })}>{t(locale, "runner.retryRequest")}</button>}
        <button className="kd-button" onClick={() => send({ type: "RELOAD" })}>{t(locale, "runner.reload")}</button>
      </>}
      <RunnerStatus state={state} locale={locale} onHome={onHome} onUnauthorized={onUnauthorized} />
    </section>
  );
}
