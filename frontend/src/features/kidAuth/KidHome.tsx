import type { ComponentType } from "react";

import type { KidHomeView } from "../../api/firstMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { useKidHome } from "./useKidHome";

export type MissionRunner = ComponentType<{
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}>;

export function KidHome({ locale, initial, onUnauthorized, Runner }: {
  locale: Locale;
  initial: KidHomeView | undefined;
  onUnauthorized: () => void;
  Runner: MissionRunner;
}) {
  const { view, busy, error, update, running, resume, returnHome } = useKidHome(initial, onUnauthorized);

  if (running && view?.mission) {
    return <Runner missionId={view.mission.mission_id} locale={locale}
      onUnauthorized={onUnauthorized} onHome={returnHome} />;
  }

  return (
    <div className="kd-form-stack">
      {view && !busy && !error && <p>{t(locale, "practice.balance")} {view.balance}</p>}
      {view?.status === "waiting_for_confirmation" && <p>{t(locale, "practice.waiting")}</p>}
      {view?.status === "ready" && <button className="kd-button" disabled={busy}
        onClick={() => void update(true)}>{t(locale, "practice.start")}</button>}
      {view?.mission && <p>{t(locale, "practice.saved")} {view.mission.blocks.flatMap((block) => block.exercise_ids).length}</p>}
      {view?.status === "started" && <button className="kd-button" disabled={busy}
        onClick={resume}>{t(locale, "practice.resume")}</button>}
      {error && <p role="alert">{t(locale, "practice.error")}</p>}
      {(error || !view || view.status === "waiting_for_confirmation") &&
        <button className="kd-button" disabled={busy} onClick={() => void update(false)}>
          {t(locale, "practice.refresh")}
        </button>}
    </div>
  );
}
