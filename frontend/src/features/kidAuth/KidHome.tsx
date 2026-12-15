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

function HomePractice({ locale, view, busy, error, refresh, start, resume }: {
  locale: Locale;
} & Pick<ReturnType<typeof useKidHome>, "view" | "busy" | "error" | "refresh" | "start" | "resume">) {
  const status = view?.status;
  const mission = view?.mission;
  return <>
    {status === "waiting_for_confirmation" && <p>{t(locale, "practice.waiting")}</p>}
    {status === "completed" && <p>{t(locale, "runner.complete")}</p>}
    {status === "expired" && <p>{t(locale, "runner.closed")}</p>}
    {(status === "ready" || status === "completed") && <>
      <p>{t(locale, "practice.coinGuide")}</p>
      <button className="kd-button" disabled={busy} onClick={start}>
        {status === "ready" ? t(locale, "practice.start") : t(locale, "practice.again")}
      </button>
    </>}
    {status === "started" && mission && <>
      <p>{t(locale, "practice.saved")} {mission.blocks.flatMap((block) => block.exercise_ids).length}</p>
      <button className="kd-button" disabled={busy} onClick={resume}>{t(locale, "practice.resume")}</button>
    </>}
    {!view && busy && <p role="status">{t(locale, "runner.loading")}</p>}
    {error && <p className="kd-form-error" role="alert">{t(locale, "practice.error")}</p>}
    {(error || status === "waiting_for_confirmation") &&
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
      </div>
    </section>
  );
}
