import { useCallback, type ComponentType } from "react";

import type { Forecast, Valley, ValleySite } from "../../api/valley";
import { t, type Locale } from "../../shared/i18n/messages";
import { outcomeLabel } from "../../shared/i18n/valleyLabels";
import { CoinReadout } from "../../shared/ui/CoinReadout";
import { focusScreen } from "../../shared/ui/focusScreen";
import { nextTurn } from "../../shared/valleyPlan";
import { hasSideChoice } from "./kidMissionChoices";
import { KingdomEntry } from "./KingdomEntry";
import { MainMissionCard, SideMissionEntry } from "./MissionHomeCards";
import { SideMissionChooser } from "./SideMissionChooser";
import { useKidHome } from "./useKidHome";
import { useKidValley } from "./useKidValley";

export type MissionRunner = ComponentType<{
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
}>;

type KingdomState = ReturnType<typeof useKidValley>;
export type KingdomExperience = ComponentType<Pick<KingdomState,
  "open" | "site" | "outcome" | "kingdom" | "error" | "checking" | "saving" | "saveError" | "act" | "leave" | "retry" | "retrySave" | "clearSaveError">
  & { locale: Locale }>;
type Props = ReturnType<typeof useKidHome> & { locale: Locale; town: KingdomState };

function PracticeStatus({
  locale, view, busy, error, failedStart, checkingPractice, refresh, retryStart, chooserOpen, notice,
}: Props) {
  return <>
    {!view && busy && <p role="status">{t(locale, "runner.loading")}</p>}
    {checkingPractice && <p role="status">{t(locale, "practice.checking")}</p>}
    {view && notice === "side-unavailable" && <p role="status">{t(locale, "missionChoice.sideChanged")}</p>}
    {error && <p className="kd-form-error" role="alert">{t(locale, "practice.error")}</p>}
    {failedStart ? <button className="kd-button" type="button" disabled={busy} onClick={retryStart}>
      {t(locale, "runner.retryRequest")}
    </button> : !chooserOpen && <button className="kd-button kid-secondary" type="button" disabled={busy} onClick={refresh}>
      {t(locale, "practice.refresh")}
    </button>}
  </>;
}

function MainChoice({ locale, view, busy, failedStart, startMain, resume, town }: Props) {
  if (!view) return null;
  const { main } = view;
  const disabled = busy || failedStart;
  const minutes = main.estimated_minutes ?? undefined;
  switch (main.status) {
    case "ready":
      return <MainMissionCard locale={locale} state="ready" minutes={minutes} onContinue={startMain} disabled={disabled}
        welcome={town.kingdom?.turn === 0} />;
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

function SideChoice({ locale, view, options, busy, failedStart, resume, openChooser }: Props) {
  if (!view || !options) return null;
  const disabled = busy || failedStart;
  return view.side.mission?.status === "started"
    ? <SideMissionEntry locale={locale} state="saved" minutes={view.side.estimated_minutes ?? undefined}
      remaining={view.side.remaining_exercises ?? undefined} disabled={disabled} onContinue={() => resume("side")} />
    : hasSideChoice(options)
      ? <SideMissionEntry locale={locale} state="available" disabled={disabled} onContinue={openChooser} />
      : null;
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

function HomeForecast({ locale, valley }: { locale: Locale; valley?: Valley }) {
  const rows = valley && nextTurn(valley);
  if (!rows?.length) return null;
  return <aside className="valley-home-forecast" data-testid="valley-home-forecast">
    <strong>{t(locale, "valley.forecast")}</strong>
    <ul>{[...new Set(rows.map((row) => outcomeLabel(locale, row)))].slice(0, 2)
      .map((label) => <li key={label}>{label}</li>)}</ul>
  </aside>;
}

function PracticeHome(props: Props) {
  const { locale, view, notice, town } = props;
  // A replayed start can close a mission after the cached kingdom snapshot.
  const replayed = notice === "completed" || notice === "expired";
  const balance = replayed ? view?.balance : view?.balance ?? town.kingdom?.balance;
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
        <MainChoice {...props} />
        <HomeForecast locale={locale} valley={town.kingdom} />
        <SideChoice {...props} />
        <KingdomEntry locale={locale} onOpen={() => town.enter()} />
        {balance !== undefined && <CoinReadout locale={locale} label={t(locale, "practice.balance")} amount={balance} />}
        <PracticeStatus {...props} />
      </div>
    </section>
  );
}

export function KidHome({ locale, scope, onUnauthorized, Runner, Town }: {
  locale: Locale;
  scope: string;
  onUnauthorized: () => void;
  Runner: MissionRunner;
  Town: KingdomExperience;
}) {
  const home = useKidHome(onUnauthorized);
  const { running, returnHome, showResult, chooserOpen } = home;
  const town = useKidValley(home.client, scope, running?.id, home.showingResult, onUnauthorized, home.updateBalance);
  const { discardOldSnapshot } = town;
  const onComplete = useCallback(() => {
    discardOldSnapshot();
    showResult();
  }, [discardOldSnapshot, showResult]);
  const props = { locale, ...home, town };
  return <div ref={town.bindSession}>
    {running && <Runner key={running.id} missionId={running.id} exerciseCount={running.count}
      slot={running.slot} curriculum={running.curriculum} locale={locale} onUnauthorized={onUnauthorized}
      onHome={returnHome} onComplete={onComplete} kingdom={home.showingResult ? town.kingdom : undefined}
      baseline={town.baseline}
      mainCompleted={home.view?.main.mission?.status === "completed"} onVisitKingdom={town.enter} />}
    {chooserOpen && <ChooseSide {...props} />}
    {!running && !chooserOpen && <PracticeHome {...props} />}
    <Town locale={locale} {...town} />
  </div>;
}
