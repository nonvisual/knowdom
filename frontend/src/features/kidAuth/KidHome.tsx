import type { ComponentType, ReactNode } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { KingdomFlag } from "../../shared/ui/KingdomFlag";
import { focusScreen } from "../../shared/ui/focusScreen";
import { hasSideChoice } from "./kidMissionChoices";
import { MainMissionCard, SideMissionEntry } from "./MissionHomeCards";
import { SideMissionChooser } from "./SideMissionChooser";
import { useKidHome } from "./useKidHome";

export type MissionRunner = ComponentType<{
  missionId: string;
  exerciseCount: number;
  curriculum: boolean;
  slot: "main" | "side";
  locale: Locale;
  onHome: (reason?: "topic-paused") => void;
  onComplete: () => void;
  onUnauthorized: () => void;
  extraChoice: ReactNode;
}>;

type Props = ReturnType<typeof useKidHome> & { locale: Locale };

function PracticeStatus({ locale, view, busy, error, failedStart, refresh, retryStart, chooserOpen, notice }: Props) {
  return <>
    {!view && busy && <p role="status">{t(locale, "runner.loading")}</p>}
    {view && notice === "side-unavailable" && <p role="status">{t(locale, "missionChoice.sideChanged")}</p>}
    {error && <p className="kd-form-error" role="alert">{t(locale, "practice.error")}</p>}
    {failedStart ? <button className="kd-button" type="button" disabled={busy} onClick={retryStart}>
      {t(locale, "runner.retryRequest")}
    </button> : !chooserOpen && <button className="kd-button kid-secondary" type="button" disabled={busy} onClick={refresh}>
      {t(locale, "practice.refresh")}
    </button>}
  </>;
}

function MainChoice({ locale, view, busy, failedStart, startMain, resume }: Props) {
  if (!view) return null;
  const { main } = view;
  const disabled = busy || failedStart;
  const minutes = main.estimated_minutes ?? undefined;
  switch (main.status) {
    case "ready":
      return <MainMissionCard locale={locale} state="ready" minutes={minutes} onContinue={startMain} disabled={disabled} />;
    case "started":
      return <MainMissionCard locale={locale} state="saved" minutes={minutes}
        remaining={main.remaining_exercises ?? undefined} onContinue={() => resume("main")} disabled={disabled} />;
    case "completed":
      return <MainMissionCard locale={locale} state="done" />;
    case "stopped":
      return <MainMissionCard locale={locale} state="stopped" />;
    case "day_off":
      return <MainMissionCard locale={locale} state="day-off" />;
    case "unavailable":
      return <MainMissionCard locale={locale} state="unavailable" />;
  }
}

function SideChoice({ locale, view, options, busy, failedStart, resume, openChooser, focusSideAction }: Props) {
  if (!view || !options) return null;
  const disabled = busy || failedStart;
  return view.side.mission?.status === "started"
    ? <SideMissionEntry locale={locale} state="saved" minutes={view.side.estimated_minutes ?? undefined}
      remaining={view.side.remaining_exercises ?? undefined} disabled={disabled} onContinue={() => resume("side")} />
    : hasSideChoice(options)
      ? <SideMissionEntry locale={locale} state="available" disabled={disabled}
        focusAction={focusSideAction} onContinue={openChooser} />
      : null;
}

function ResultChoice(props: Props) {
  const currentSide = props.view?.side.mission;
  const staleResume = currentSide?.status === "started" && currentSide.mission_id === props.running?.id;
  return <>
    {props.view?.main.mission?.status === "completed" && <KingdomFlag locale={props.locale} />}
    {!staleResume && <SideChoice {...props} />}
    <PracticeStatus {...props} />
  </>;
}

function ChooseSide(props: Props) {
  if (!props.options) return null;
  const { locale, options, busy, failedStart, closeChooser, startSide } = props;
  return <div className="kd-form-stack">
    <SideMissionChooser locale={locale} options={options} disabled={busy || failedStart}
      onBack={closeChooser} onStart={startSide} />
    {busy && <p role="status">{t(locale, "runner.loading")}</p>}
    {failedStart && <PracticeStatus {...props} />}
  </div>;
}

function Kingdom(props: Props) {
  const { locale, view, notice } = props;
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
        {notice === "topic-paused" && <p role="status">{t(locale, "daily.topicStopped")}</p>}
        {notice === "completed" && view && <p role="status">{t(locale, "runner.complete")}</p>}
        {notice === "expired" && view && <p role="status">{t(locale, "runner.closed")}</p>}
        {view && <CoinReadout locale={locale} label={t(locale, "practice.balance")} amount={view.balance} />}
        <MainChoice {...props} />
        <SideChoice {...props} />
        <PracticeStatus {...props} />
      </div>
    </section>
  );
}

export function KidHome({ locale, onUnauthorized, Runner }: {
  locale: Locale;
  onUnauthorized: () => void;
  Runner: MissionRunner;
}) {
  const home = useKidHome(onUnauthorized);
  const { running, returnHome, showResult, chooserOpen } = home;
  const props = { locale, ...home };
  return <>
    {running && <div hidden={chooserOpen}>
      <Runner key={running.id} missionId={running.id} exerciseCount={running.count}
        slot={running.slot} curriculum={running.curriculum} locale={locale} onUnauthorized={onUnauthorized}
        onHome={returnHome} onComplete={showResult} extraChoice={!chooserOpen && <ResultChoice {...props} />} />
    </div>}
    {chooserOpen && <ChooseSide {...props} />}
    {!running && !chooserOpen && <Kingdom {...props} />}
  </>;
}
