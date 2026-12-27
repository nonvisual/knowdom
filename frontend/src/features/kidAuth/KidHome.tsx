import type { ComponentType, ReactNode } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { KingdomFlag } from "../../shared/ui/KingdomFlag";
import { focusScreen } from "../../shared/ui/focusScreen";
import { useKidHome } from "./useKidHome";

export type MissionRunner = ComponentType<{
  missionId: string;
  exerciseCount: number;
  curriculum: boolean;
  locale: Locale;
  onHome: (reason?: "topic-paused") => void;
  onComplete: () => void;
  onUnauthorized: () => void;
  extraChoice: ReactNode;
}>;

const missionChoices = ["fresh", "reinforcement"] as const;

type HomeProps = ReturnType<typeof useKidHome> & { locale: Locale };

function AnotherRound({ locale, view, busy, start, failedChoice }: Pick<HomeProps,
  "locale" | "view" | "busy" | "start" | "failedChoice">) {
  if (view?.status !== "completed" || !view.mission || !view.available_mission_types.includes("extra")) return null;
  return <button className="kd-button kid-secondary" onClick={() => start("extra")}
    disabled={busy || (failedChoice !== undefined && failedChoice !== "extra")}>
    {t(locale, "daily.anotherRound")}
  </button>;
}

function ResultChoice(props: HomeProps) {
  const { locale, view, running, error, busy, refresh } = props;
  return <>
    {running && running.id === view?.mission?.mission_id && <AnotherRound {...props} />}
    {error && <p className="kd-form-error" role="alert">{t(locale, "practice.error")}</p>}
    {error && !view && <button className="kd-button kid-secondary" disabled={busy} onClick={refresh}>
      {t(locale, "practice.refresh")}
    </button>}
  </>;
}

function mayRefreshPractice(view: HomeProps["view"]) {
  if (!view) return false;
  const { status, mission, available_mission_types: choices } = view;
  return status === "waiting_for_confirmation" || status === "ready" || view.daily_completed
    || mission?.source_receipt_id === null || (status !== "started" && choices.includes("daily"));
}

function HomePractice(props: HomeProps) {
  const { locale, view, busy, error, refresh, failedChoice } = props;
  const retryChoice = view?.available_mission_types.find((choice) => choice === failedChoice);
  return <>
    <Today {...props} />
    <SchoolPractice {...props} />
    {!view && busy && <p role="status">{t(locale, "runner.loading")}</p>}
    {error && <p className="kd-form-error" role="alert">{t(locale, "practice.error")}</p>}
    {(error || mayRefreshPractice(view)) && !retryChoice &&
      <button className="kd-button kid-secondary" disabled={busy} onClick={refresh}>
        {t(locale, "practice.refresh")}
      </button>}
  </>;
}

function Today({ locale, view, busy, start, resume, failedChoice, topicStopped }: HomeProps) {
  if (!view) return null;
  const { status, mission, available_mission_types: choices } = view;
  const active = status === "started";
  const daily = choices.includes("daily");
  const done = view.daily_completed === true;
  const retryChoice = choices.find((choice) => choice === failedChoice);
  return <>
    {done && <KingdomFlag locale={locale} />}
    <AnotherRound locale={locale} view={view} busy={busy} start={start} failedChoice={failedChoice} />
    {!done && status === "completed" && <p>{t(locale, "runner.complete")}</p>}
    {!active && daily && !done && <div className="kid-mission-resume">
      <button className="kd-button" aria-describedby="daily-duration"
        disabled={busy || (retryChoice !== undefined && retryChoice !== "daily")} onClick={() => start("daily")}>
        {t(locale, "daily.start")}
      </button>
      <p id="daily-duration">{t(locale, "daily.duration")}</p>
    </div>}
    {!topicStopped && status !== "expired" && !active && !daily && !choices.includes("extra") &&
      <p>{t(locale, "daily.noneAvailable")}</p>}
    {status === "expired" && <p>{t(locale, "runner.closed")}</p>}
    {active && mission && <div className="kid-mission-resume">
      <button className="kd-button" disabled={busy} onClick={resume}>{t(locale, "practice.resume")}</button>
      {mission.source_receipt_id === null && <p>{t(locale, "daily.duration")}</p>}
      <p>{t(locale, "practice.saved")} {mission.blocks.flatMap((block) => block.exercise_ids).length}</p>
    </div>}
  </>;
}

function SchoolPractice({ locale, view, busy, start, failedChoice }: HomeProps) {
  if (!view) return null;
  const { status, mission, available_mission_types: choices } = view;
  const active = status === "started";
  const retryChoice = choices.find((choice) => choice === failedChoice);
  if (!missionChoices.some((type) => choices.includes(type)) && !mission?.source_receipt_id
    && status !== "waiting_for_confirmation") return null;
  return <>
    <strong>{t(locale, "daily.extra")}</strong>
    <div className="kid-mission-choices">
      {missionChoices.map((type) => {
        const fresh = type === "fresh";
        const available = !active && view.available_mission_types.includes(type);
        const retryOther = retryChoice !== undefined && retryChoice !== type;
        let description: string;
        if (active) description = t(locale, "practice.finishMission");
        else if (!available && fresh && status === "waiting_for_confirmation") description = t(locale, "practice.waiting");
        else if (!available) description = fresh ? t(locale, "practice.freshLocked") : t(locale, "practice.reinforcementLocked");
        else if (retryOther) description = t(locale, "practice.retryMission");
        else description = fresh ? t(locale, "practice.freshCoins") : t(locale, "practice.reinforcementCoins");
        const descriptionId = `kid-mission-${type}-description`;
        return <div key={type} className={`kid-mission-card kid-mission-${type}`}>
          <span className="kid-mission-mark" aria-hidden="true" />
          <button className="kd-button" disabled={!available || busy || retryOther}
            aria-describedby={descriptionId} onClick={() => start(type)}>
            {fresh ? t(locale, "practice.fresh") : t(locale, "practice.reinforcement")}
          </button>
          <p id={descriptionId}>{description}</p>
        </div>;
      })}
    </div>
  </>;
}

export function KidHome({ locale, onUnauthorized, Runner }: {
  locale: Locale;
  onUnauthorized: () => void;
  Runner: MissionRunner;
}) {
  const home = useKidHome(onUnauthorized);
  const { view, running, returnHome, showResult } = home;

  if (running) {
    return <Runner key={running.id} missionId={running.id} exerciseCount={running.count}
      curriculum={running.curriculum} locale={locale}
      onUnauthorized={onUnauthorized} onHome={returnHome} onComplete={showResult}
      extraChoice={running.curriculum ? <ResultChoice locale={locale} {...home} /> : null} />;
  }

  return (
    <section className="kid-home" aria-labelledby="kid-home-title">
      <header className="kid-home-banner">
        <svg aria-hidden="true" viewBox="0 0 64 72" width="64" height="72">
          <path d="M4 4h56v35c0 11-11 21-28 29C15 60 4 50 4 39Z"
            fill="#f7e9cc" stroke="#eaba53" strokeWidth="3" />
          <path d="M17 47V25l8 6 7-13 7 13 8-6v22Zm5-6h20" fill="none"
            stroke="#285d49" strokeWidth="3" strokeLinejoin="round" />
        </svg>
        <h1 className="kd-display-heading" id="kid-home-title" tabIndex={-1} ref={focusScreen}>
          {t(locale, "practice.kingdom")}
        </h1>
      </header>
      <div className="kid-home-body kd-form-stack">
        {home.topicStopped && <p role="status">{t(locale, "daily.topicStopped")}</p>}
        {view && <CoinReadout locale={locale} label={t(locale, "practice.balance")} amount={view.balance} />}
        <HomePractice locale={locale} {...home} />
      </div>
    </section>
  );
}
