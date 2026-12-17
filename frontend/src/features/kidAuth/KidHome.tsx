import type { ComponentType } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { focusScreen } from "../../shared/ui/focusScreen";
import { useKidHome } from "./useKidHome";

export type MissionRunner = ComponentType<{
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}>;

function HomePractice({ locale, view, busy, error, refresh, start, resume, failedChoice }: {
  locale: Locale;
} & Pick<ReturnType<typeof useKidHome>, "view" | "busy" | "error" | "refresh" | "start" | "resume" | "failedChoice">) {
  const status = view?.status;
  const mission = view?.mission;
  const choices = view?.available_mission_types;
  const waiting = status === "waiting_for_confirmation" && choices !== undefined;
  const retryChoice = choices?.find((choice) => choice === failedChoice);
  return <>
    {waiting && <p>{t(locale, "practice.waiting")}</p>}
    {status === "completed" && <p>{t(locale, "runner.complete")}</p>}
    {status === "expired" && <p>{t(locale, "runner.closed")}</p>}
    {choices?.map((choice) => <div key={choice}>
      <button className="kd-button" disabled={busy || (retryChoice !== undefined && retryChoice !== choice)}
        onClick={() => start(choice)}>
        {choice === "fresh" ? t(locale, "practice.fresh") : t(locale, "practice.reinforcement")}
      </button>
      <p>{choice === "fresh" ? t(locale, "practice.freshCoins") : t(locale, "practice.reinforcementCoins")}</p>
    </div>)}
    {status === "started" && mission?.status === "started" && <>
      <p>{t(locale, "practice.saved")} {mission.blocks.flatMap((block) => block.exercise_ids).length}</p>
      <button className="kd-button" disabled={busy} onClick={resume}>{t(locale, "practice.resume")}</button>
    </>}
    {!view && busy && <p role="status">{t(locale, "runner.loading")}</p>}
    {error && <p className="kd-form-error" role="alert">{t(locale, "practice.error")}</p>}
    {((error && !retryChoice) || waiting) &&
      <button className="kd-button kid-secondary" disabled={busy} onClick={refresh}>
        {t(locale, "practice.refresh")}
      </button>}
  </>;
}

export function KidHome({ locale, onUnauthorized, Runner }: {
  locale: Locale;
  onUnauthorized: () => void;
  Runner: MissionRunner;
}) {
  const home = useKidHome(onUnauthorized);
  const { view, missionId, returnHome } = home;

  if (missionId) {
    return <Runner missionId={missionId} locale={locale}
      onUnauthorized={onUnauthorized} onHome={returnHome} />;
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
        {view && <CoinReadout locale={locale} label={t(locale, "practice.balance")} amount={view.balance} />}
        <HomePractice locale={locale} {...home} />
        {view && view.available_mission_types === undefined && <p role="status">{t(locale, "practice.update")}</p>}
      </div>
    </section>
  );
}
