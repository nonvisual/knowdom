import { use, useCallback, useState, type FormEvent } from "react";

import { clearPendingStart } from "../../api/firstMission";
import { lockKid, pairTablet, readKidSession, unlockKid, type KidSession } from "../../api/kidAuth";
import { RequestError } from "../../api/onboarding";
import { clearPendingValley, keepPendingValleyFor } from "../../api/valley";
import { watchKidActivity } from "./watchKidActivity";

type Screen = KidSession | { status: "unavailable" };
type Message = "tablet.error" | "tablet.badCode" | "tablet.badPin" | "tablet.pinLocked";

const locked: KidSession = { status: "locked", kid_id: null, expires_at: null };

function clearPendingActions() {
  clearPendingStart();
  clearPendingValley();
}

export function kidScope(session: KidSession) {
  return `${session.kid_id}:${session.session_id ?? session.expires_at}`;
}

export async function restoreKidSession(): Promise<Screen> {
  try {
    const session = await readKidSession();
    keepPendingValleyFor(session.status === "unlocked" ? kidScope(session) : undefined);
    return session;
  } catch {
    return { status: "unavailable" };
  }
}

export function useKidAuth(initial: Promise<Screen>) {
  const [screen, setScreen] = useState(use(initial));
  const [selected, setSelected] = useState(false);
  const [switching, setSwitching] = useState(false);
  const pairing = screen.status === "unpaired" || switching;
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>();
  const watchExpiry = useCallback((element: HTMLElement | null) => {
    if (!element || screen.status !== "unlocked") return;
    return watchKidActivity(element, screen, () => {
      clearPendingActions();
      setSelected(false);
      setScreen(locked);
    });
  }, [screen]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const value = String(new FormData(form).get("secret"));
    form.reset();
    setBusy(true);
    setMessage(undefined);
    try {
      if (pairing) {
        await pairTablet({ code: value.trim() });
        setSwitching(false);
        setSelected(false);
      }
      else await unlockKid({ pin: value });
      setScreen(await restoreKidSession());
    } catch (error) {
      if (error instanceof RequestError && error.code === "pairing_required") {
        setSelected(false);
        setScreen({ status: "unpaired", kid_id: null, expires_at: null });
      } else if (error instanceof RequestError && error.code === "pin_locked") {
        setMessage("tablet.pinLocked");
      } else if (error instanceof RequestError && error.code === "invalid_pin") {
        setMessage("tablet.badPin");
      } else if (error instanceof RequestError && error.status === 401 && pairing) {
        setMessage("tablet.badCode");
      } else setMessage("tablet.error");
    } finally {
      setBusy(false);
    }
  }

  async function lock() {
    setBusy(true);
    setMessage(undefined);
    try {
      await lockKid();
      clearPendingActions();
      setSelected(false);
      setScreen(locked);
    } catch {
      setMessage("tablet.error");
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    setScreen(await restoreKidSession());
  }

  return {
    pairing, togglePairing: () => { setMessage(undefined); setSwitching(!switching); },
    screen, selected, setSelected, busy, message, submit, lock, retry, watchExpiry,
    onUnauthorized: () => { clearPendingActions(); setSelected(false); setScreen(locked); },
  };
}
