import { useState, type ComponentType } from "react";

import { readKidHome, startFirstMission, type KidHomeView } from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";
import { t, type Locale } from "../../shared/i18n/messages";

export type MissionRunner = ComponentType<{
  missionId: string;
  locale: Locale;
  onHome: () => void;
  onUnauthorized: () => void;
}>;

export async function restoreKidHome() {
  try {
    return await readKidHome();
  } catch {
    return undefined;
  }
}

export function KidHome({ locale, initial, onUnauthorized, Runner }: {
  locale: Locale;
  initial: KidHomeView | undefined;
  onUnauthorized: () => void;
  Runner: MissionRunner;
}) {
  const [view, setView] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(!initial);
  const [key] = useState(() => crypto.randomUUID());
  const [running, setRunning] = useState(false);

  async function update(start: boolean) {
    setBusy(true);
    setError(false);
    try {
      if (start && view) {
        const mission = await startFirstMission(key);
        setView({ ...view, mission, status: mission.status });
        setRunning(mission.status === "started");
      } else {
        setView(await readKidHome());
      }
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) onUnauthorized();
      else setError(true);
    } finally {
      setBusy(false);
    }
  }

  if (running && view?.mission) {
    return <Runner missionId={view.mission.mission_id} locale={locale}
      onUnauthorized={onUnauthorized} onHome={() => { setRunning(false); void update(false); }} />;
  }

  return (
    <div className="kd-form-stack">
      {view && !busy && !error && <p>{t(locale, "practice.balance")} {view.balance}</p>}
      {view?.status === "waiting_for_confirmation" && <p>{t(locale, "practice.waiting")}</p>}
      {view?.status === "ready" && <button className="kd-button" disabled={busy}
        onClick={() => void update(true)}>{t(locale, "practice.start")}</button>}
      {view?.mission && <p>{t(locale, "practice.saved")} {view.mission.blocks[0].exercise_ids.length}</p>}
      {view?.status === "started" && <button className="kd-button" disabled={busy}
        onClick={() => setRunning(true)}>{t(locale, "practice.resume")}</button>}
      {error && <p role="alert">{t(locale, "practice.error")}</p>}
      {(error || !view || view.status === "waiting_for_confirmation") &&
        <button className="kd-button" disabled={busy} onClick={() => void update(false)}>
          {t(locale, "practice.refresh")}
        </button>}
    </div>
  );
}
