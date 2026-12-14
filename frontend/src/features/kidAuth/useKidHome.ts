import { useState } from "react";

import { readKidHome, startFirstMission, type KidHomeView } from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";

export async function restoreKidHome() {
  try {
    return await readKidHome();
  } catch {
    return undefined;
  }
}

export function useKidHome(initial: KidHomeView | undefined, onUnauthorized: () => void) {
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

  function returnHome() {
    setRunning(false);
    void update(false);
  }

  return { view, busy, error, update, running, resume: () => setRunning(true), returnHome };
}
