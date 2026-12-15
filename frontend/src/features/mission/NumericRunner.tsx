import { useMachine } from "@xstate/react";
import { type FormEvent } from "react";
import type { SnapshotFrom } from "xstate";

import { t, type Locale } from "../../shared/i18n/messages";
import { formatMathNumber, signs } from "../../shared/mathNotation";
import { useActiveTime } from "./activeTime";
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
        <p role={state.value === "InvalidAnswer" ? "alert" : "status"}>
          {feedbackMessages[state.value]}
          {state.value === "Reveal" && revealed && <> <strong>
            {revealed.split("R").map((part) => formatMathNumber(Number(part))).join(" R ")}
          </strong></>}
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

function RunnerStatus({ state, locale, onHome, onUnauthorized, onAgain }: {
  state: RunnerState;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
  onAgain: () => void;
}) {
  switch (state.value) {
    case "MissionBriefing":
    case "VerdictPending":
    case "StartingPractice":
      return <p role="status">{t(locale, "runner.loading")}</p>;
    case "Locked":
      return <button className="kd-button" onClick={onUnauthorized}>{t(locale, "runner.unlockAgain")}</button>;
    case "RewardMoment":
    case "MissionComplete":
    case "StartFailed": {
      const reward = state.context.progress?.reward;
      const basis = reward?.material && {
        new: t(locale, "practice.newCoins"),
        mixed: t(locale, "practice.mixedCoins"),
        review: t(locale, "practice.reviewCoins"),
      }[reward.material];
      return <>
        {reward && reward.amount > 0
          ? <p className={state.value === "RewardMoment" ? "numeric-reward" : undefined} role="status">
            {t(locale, "runner.reward")} {reward.amount}
          </p>
          : <p role="status">{t(locale, "runner.complete")}</p>}
        {basis && <p>{basis}</p>}
        {reward?.amount === 0 && <p>{t(locale, "practice.capReached")}</p>}
        {state.value === "StartFailed" && <p role="alert">{t(locale, "practice.error")}</p>}
        <button className="kd-button" onClick={onAgain}>{t(locale, "practice.again")}</button>
        <button className="kd-button" onClick={onHome}>{t(locale, "runner.home")}</button>
      </>;
    }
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
    <progress max={12} value={done} aria-label={t(locale, "runner.title")} />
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

export function NumericRunner({ missionId, locale, onHome, onUnauthorized }: {
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}) {
  const [state, send] = useMachine(numericRunner, { input: { missionId } });
  const { progress, pending } = state.context;
  const prompt = pending?.prompt ?? progress?.prompt;
  const promptKey = `${prompt?.exercise_id}:${prompt?.phase}`;
  const timer = useActiveTime(promptKey);
  const canAnswer = state.matches("ExercisePrompt") || state.matches("RetryWithHint");
  const advance = () => send({ type: "CONTINUE" });
  const operands = prompt?.parameters.operands.map(formatMathNumber);
  const operation = prompt?.parameters.operation ?? "addition";
  const sign = signs[operation];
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

  return (
    <section className="kd-form-stack numeric-runner">
      <h2>{t(locale, "runner.title")}</h2>
      <PracticeCount state={state} locale={locale} />
      {operands && <div className="numeric-calculation" role="img" aria-label={operands.join(` ${sign} `)}>
        {prompt?.parameters.layout === "inline" || operation === "division"
          ? operands.join(` ${sign} `) : operands.map((operand, index) => <div key={index} aria-hidden="true">
          {index === operands.length - 1 && <span>{sign}</span>}
          {operand}
        </div>)}
      </div>}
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
      <RunnerStatus state={state} locale={locale} onHome={onHome} onUnauthorized={onUnauthorized}
        onAgain={() => send({ type: "PRACTISE_AGAIN" })} />
    </section>
  );
}
