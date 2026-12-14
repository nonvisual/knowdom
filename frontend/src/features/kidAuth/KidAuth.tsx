import { use, useCallback, useState, type FormEvent } from "react";

import { lockKid, pairTablet, readKidSession, unlockKid, type KidSession } from "../../api/kidAuth";
import { RequestError } from "../../api/onboarding";
import { type KidHomeView } from "../../api/firstMission";
import { t, type Locale } from "../../shared/i18n/messages";
import "../../shared/ui/theme.css";
import "../../shared/ui/forms.css";
import "./KidAuth.css";
import { KidHome, restoreKidHome, type MissionRunner } from "./KidHome";

type Screen = (KidSession & { home?: KidHomeView }) | { status: "unavailable" };
type Message = "tablet.error" | "tablet.badCode" | "tablet.badPin" | "tablet.pinLocked";

const locked: KidSession = { status: "locked", kid_id: null, expires_at: null };

export async function restoreKidSession(): Promise<Screen> {
  try {
    const session = await readKidSession();
    return session.status === "unlocked" ? { ...session, home: await restoreKidHome() } : session;
  } catch {
    return { status: "unavailable" };
  }
}

export function KidAuth({ locale, initial, Runner }: {
  locale: Locale; initial: Promise<Screen>; Runner: MissionRunner;
}) {
  const [screen, setScreen] = useState(use(initial));
  const [selected, setSelected] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>();
  const expires = screen.status === "unlocked" ? screen.expires_at : null;
  const watchExpiry = useCallback((element: HTMLParagraphElement | null) => {
    if (!element || !expires) return;
    const timer = window.setTimeout(() => {
      setSelected(false);
      setScreen(locked);
    }, Math.max(0, Date.parse(expires) - Date.now()));
    return () => window.clearTimeout(timer);
  }, [expires]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const value = String(new FormData(form).get("secret"));
    form.reset();
    setBusy(true);
    setMessage(undefined);
    try {
      if (screen.status === "unpaired") await pairTablet({ code: value.trim() });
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
      } else if (error instanceof RequestError && error.status === 401 && screen.status === "unpaired") {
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
      setSelected(false);
      setScreen(locked);
    } catch {
      setMessage("tablet.error");
    } finally {
      setBusy(false);
    }
  }

  const unpaired = screen.status === "unpaired";
  const messages = {
    "tablet.error": t(locale, "tablet.error"),
    "tablet.badCode": t(locale, "tablet.badCode"),
    "tablet.badPin": t(locale, "tablet.badPin"),
    "tablet.pinLocked": t(locale, "tablet.pinLocked"),
  };
  return (
    <main className="kd-theme kid-auth">
      <section className="kid-auth-card kd-form-stack">
        <h1 className="kd-display-heading">
          {unpaired ? t(locale, "tablet.pairHeading") : t(locale, "tablet.kidHeading")}
        </h1>
        {message && <p className="kd-form-error" role="alert">{messages[message]}</p>}
        {screen.status === "unavailable" && <>
          <p role="alert">{t(locale, "tablet.error")}</p>
          <button className="kd-button" onClick={async () => setScreen(await restoreKidSession())}>
            {t(locale, "onboarding.retry")}
          </button>
        </>}
        {screen.status === "locked" && !selected && (
          <button className="kd-button" onClick={() => setSelected(true)}>
            <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 8a8 8 0 0 1 16 0Z" />
            </svg>{" "}{t(locale, "tablet.avatar")}
          </button>
        )}
        {(unpaired || (screen.status === "locked" && selected)) && (
          <form onSubmit={submit} key={screen.status}>
            <fieldset className="kd-fieldset kd-form-stack" disabled={busy}>
              <label className="kd-field kd-field-label">
                {unpaired ? t(locale, "tablet.code") : t(locale, "tablet.pin")}
                <input className="kd-text-input" name="secret" type="password" autoComplete="off"
                  inputMode={unpaired ? "text" : "numeric"} maxLength={unpaired ? 128 : 4}
                  pattern={unpaired ? undefined : "[0-9]{4}"} required />
              </label>
              <button className="kd-button">
                {unpaired ? t(locale, "tablet.pair") : t(locale, "tablet.unlock")}
              </button>
            </fieldset>
          </form>
        )}
        {screen.status === "unlocked" && <>
          <p ref={watchExpiry} role="status">{t(locale, "tablet.unlocked")}</p>
          <KidHome locale={locale} initial={screen.home} Runner={Runner}
            onUnauthorized={() => { setSelected(false); setScreen(locked); }} />
          <button className="kd-button" disabled={busy} onClick={() => void lock()}>
            {t(locale, "tablet.lock")}
          </button>
        </>}
      </section>
    </main>
  );
}
