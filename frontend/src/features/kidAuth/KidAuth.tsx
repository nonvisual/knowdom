import { t, type Locale } from "../../shared/i18n/messages";
import "../../shared/ui/theme.css";
import "../../shared/ui/forms.css";
import "./KidAuth.css";
import { KidHome, type MissionRunner } from "./KidHome";
import { restoreKidSession, useKidAuth } from "./useKidAuth";

export { restoreKidSession };

export function KidAuth({ locale, initial, Runner }: {
  locale: Locale; initial: ReturnType<typeof restoreKidSession>; Runner: MissionRunner;
}) {
  const { screen, selected, setSelected, busy, message, submit, lock, retry, watchExpiry, onUnauthorized } =
    useKidAuth(initial);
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
          <button className="kd-button" onClick={retry}>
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
          <KidHome locale={locale} initial={screen.home} Runner={Runner} onUnauthorized={onUnauthorized} />
          <button className="kd-button" disabled={busy} onClick={() => void lock()}>
            {t(locale, "tablet.lock")}
          </button>
        </>}
      </section>
    </main>
  );
}
