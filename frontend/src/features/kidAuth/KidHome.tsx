import { useState } from "react";

import { readKidHome, startFirstMission, type KidHomeView } from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";
import { t, type Locale } from "../../shared/i18n/messages";

export async function restoreKidHome() {
  try {
    return await readKidHome();
  } catch {
    return undefined;
  }
}

export function KidHome({ locale, initial, onUnauthorized }: {
  locale: Locale;
  initial: KidHomeView | undefined;
  onUnauthorized: () => void;
}) {
  const [view, setView] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(!initial);
  const [key] = useState(() => crypto.randomUUID());

  async function update(start: boolean) {
    setBusy(true);
    setError(false);
    try {
      if (start && view) {
        const mission = await startFirstMission(key);
        setView({ ...view, mission, status: mission.status });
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

  return (
    <div className="kd-form-stack">
      {view && <p>{t(locale, "practice.balance")} {view.balance}</p>}
      {view?.status === "waiting_for_confirmation" && <p>{t(locale, "practice.waiting")}</p>}
      {view?.status === "ready" && <button className="kd-button" disabled={busy}
        onClick={() => void update(true)}>{t(locale, "practice.start")}</button>}
      {view?.mission && <p>{t(locale, "practice.saved")} {view.mission.blocks[0].exercise_ids.length}</p>}
      {error && <p role="alert">{t(locale, "practice.error")}</p>}
      {(!view || view.status === "waiting_for_confirmation") &&
        <button className="kd-button" disabled={busy} onClick={() => void update(false)}>
          {t(locale, "practice.refresh")}
        </button>}
    </div>
  );
}
