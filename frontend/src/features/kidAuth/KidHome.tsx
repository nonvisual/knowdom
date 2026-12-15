import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ComponentType } from "react";

import type { KidHomeView } from "../../api/firstMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { useKidHome } from "./useKidHome";

export type MissionRunner = ComponentType<{
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}>;

type KidHomeProps = {
  locale: Locale;
  initial: KidHomeView | undefined;
  onUnauthorized: () => void;
  Runner: MissionRunner;
};

export function KidHome(props: KidHomeProps) {
  const [client] = useState(() => new QueryClient());
  return <QueryClientProvider client={client}><KidHomeContent {...props} /></QueryClientProvider>;
}

function KidHomeContent({ locale, initial, onUnauthorized, Runner }: KidHomeProps) {
  const { view, busy, loadFailed, startFailed, begin, refresh, running, resume, returnHome } =
    useKidHome(initial, onUnauthorized);
  if (running) {
    return <Runner missionId={running} locale={locale}
      onUnauthorized={onUnauthorized} onHome={returnHome} />;
  }
  const canStart = view?.status === "ready" || view?.status === "completed";

  return (
    <div className="kd-form-stack">
      {view && !busy && !loadFailed && <p>{t(locale, "practice.balance")} {view.balance}</p>}
      {view?.status === "waiting_for_confirmation" && <p>{t(locale, "practice.waiting")}</p>}
      {canStart && <>
        <p>{t(locale, "practice.coinGuide")}</p>
        <button className="kd-button" disabled={busy} onClick={() => void begin()}>
          {view.status === "ready" ? t(locale, "practice.start") : t(locale, "practice.again")}
        </button>
      </>}
      {view?.status === "started" && view.mission && <>
        <p>{t(locale, "practice.saved")} {view.mission.blocks.flatMap((block) => block.exercise_ids).length}</p>
        <button className="kd-button" disabled={busy} onClick={resume}>{t(locale, "practice.resume")}</button>
      </>}
      {(loadFailed || startFailed) && <p role="alert">{t(locale, "practice.error")}</p>}
      {(loadFailed || !view || view.status === "waiting_for_confirmation") &&
        <button className="kd-button" disabled={busy} onClick={() => void refresh()}>
          {t(locale, "practice.refresh")}
        </button>}
    </div>
  );
}
