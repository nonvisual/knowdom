import { useMachine } from "@xstate/react";
import { type FormEvent } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { formatMathNumber } from "../../shared/mathNotation";
import { numericRunner } from "./numericRunnerMachine";
import "./NumericRunner.css";

const plus = "+";

export function NumericRunner({ missionId, locale, onHome, onUnauthorized }: {
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}) {
  const [state, send] = useMachine(numericRunner, { input: { missionId } });
  const { progress, verdict, pending } = state.context;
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
      {(state.matches("MissionBriefing") || state.matches("VerdictPending")) &&
        <p role="status">{t(locale, "runner.loading")}</p>}
      {state.matches("VerdictCorrect") && <p role="status">{t(locale, "runner.correct")}</p>}
      {state.matches("VerdictIncorrect") && <p role="status">{t(locale, "runner.incorrect")}</p>}
      {state.matches("Reveal") && verdict?.reveal_answer &&
        <p role="status">{t(locale, "runner.reveal")} <strong>{formatMathNumber(Number(verdict.reveal_answer))}</strong></p>}
      {state.matches("InvalidAnswer") && <p role="alert">{t(locale, "runner.invalid")}</p>}
      {(state.matches("VerdictCorrect") || state.matches("VerdictIncorrect")
        || state.matches("Reveal") || state.matches("InvalidAnswer")) &&
        <button className="kd-button" onClick={advance}>{t(locale, "runner.continue")}</button>}
      {(state.matches("LoadFailed") || state.matches("SubmitFailed")) && <>
        <p role="alert">{t(locale, "runner.error")}</p>
        {state.matches("SubmitFailed") && <button className="kd-button"
          onClick={() => send({ type: "RETRY_REQUEST" })}>{t(locale, "runner.retryRequest")}</button>}
        <button className="kd-button" onClick={() => send({ type: "RELOAD" })}>{t(locale, "runner.reload")}</button>
      </>}
      {state.matches("RewardMoment") && progress?.reward &&
        <p className="numeric-reward" role="status">{t(locale, "runner.reward")} {progress.reward.amount}</p>
      }
      {state.matches("MissionComplete") && <p role="status">{t(locale, "runner.complete")}</p>}
      {state.matches("Unavailable") && <p role="status">{t(locale, "runner.closed")}</p>}
      {state.matches("Locked") &&
        <button className="kd-button" onClick={onUnauthorized}>{t(locale, "runner.unlockAgain")}</button>}
      {(state.matches("RewardMoment") || state.matches("MissionComplete") || state.matches("Unavailable")) &&
        <button className="kd-button" onClick={onHome}>
          {t(locale, "runner.home")}
        </button>}
    </section>
  );
}
