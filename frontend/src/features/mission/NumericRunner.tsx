import { useMachine } from "@xstate/react";
import { type FormEvent } from "react";
import type { SnapshotFrom } from "xstate";

import { t, type Locale } from "../../shared/i18n/messages";
import { formatMathNumber } from "../../shared/mathNotation";
import { numericRunner } from "./numericRunnerMachine";
import { VerdictReport } from "./VerdictReport";
import "./NumericRunner.css";

const plus = "+";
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
        <p role={state.value === "InvalidAnswer" ? "alert" : "status"}>
          {feedbackMessages[state.value]}
          {state.value === "Reveal" && revealed && <> <strong>{formatMathNumber(Number(revealed))}</strong></>}
        </p>
        {attempt && <VerdictReport key={attempt} attempt={attempt} mission={state.context.missionId}
          locale={locale} onUnauthorized={onUnauthorized} />}
        <button className="kd-button" onClick={onContinue}>{t(locale, "runner.continue")}</button>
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
    case "RewardMoment":
    case "MissionComplete":
    case "Unavailable": {
      const reward = state.context.progress?.reward;
      return <>
        {state.value === "RewardMoment" && reward &&
          <p className="numeric-reward" role="status">{t(locale, "runner.reward")} {reward.amount}</p>}
        {state.value === "MissionComplete" && <p role="status">{t(locale, "runner.complete")}</p>}
        {state.value === "Unavailable" && <p role="status">{t(locale, "runner.closed")}</p>}
        <button className="kd-button" onClick={onHome}>{t(locale, "runner.home")}</button>
      </>;
    }
    default:
      return null;
  }
}

export function NumericRunner({ missionId, locale, onHome, onUnauthorized }: {
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}) {
  const [state, send] = useMachine(numericRunner, { input: { missionId } });
  const { progress, pending } = state.context;
  const prompt = pending?.prompt ?? progress?.prompt;
  const canAnswer = state.matches("ExercisePrompt") || state.matches("RetryWithHint");
  const advance = () => send({ type: "CONTINUE" });
  const operands = prompt?.parameters.operands.map(formatMathNumber);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const answer = new FormData(form).get("answer");
    if (typeof answer === "string" && answer.trim()) {
      send({ type: "SUBMIT", answer, key: crypto.randomUUID() });
    }
  }

  return (
    <section className="kd-form-stack numeric-runner">
      <h2>{t(locale, "runner.title")}</h2>
      {operands && <div className="numeric-calculation" role="img" aria-label={operands.join(" + ")}>
        {operands.map((operand, index) => <div key={index} aria-hidden="true">
          {index === operands.length - 1 && <span>{plus}</span>}
          {operand}
        </div>)}
      </div>}
      {state.matches("RetryWithHint") && <p>{t(locale, "runner.hint")}</p>}
      {canAnswer && <form className="kd-form-stack" onSubmit={submit}
        key={`${prompt?.exercise_id}:${prompt?.phase}`}>
        <label className="kd-field kd-field-label">
          {t(locale, "runner.answer")}
          <input className="kd-text-input" name="answer" required maxLength={32}
            autoComplete="off" inputMode="decimal" />
        </label>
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
