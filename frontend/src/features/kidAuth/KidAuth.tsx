import { LanguageSwitch, useLanguage } from "../../shared/i18n/LanguageSwitch";
import { t, type Locale } from "../../shared/i18n/messages";
import "../../shared/ui/theme.css";
import "../../shared/ui/forms.css";
import "./KidAuth.css";
import { KidHome, type KingdomExperience, type MissionRunner } from "./KidHome";
import { restoreKidSession, useKidAuth } from "./useKidAuth";

export { restoreKidSession };

export function KidAuth({ locale: initialLocale, initial, Runner, Town }: {
  locale: Locale; initial: ReturnType<typeof restoreKidSession>; Runner: MissionRunner; Town: KingdomExperience;
}) {
  const { locale, change } = useLanguage(initialLocale);
  const { screen, selected, setSelected, pairing, togglePairing, busy, message, submit, lock, retry, watchExpiry, onUnauthorized } =
    useKidAuth(initial);
  const messages = {
    "tablet.error": t(locale, "tablet.error"),
    "tablet.badCode": t(locale, "tablet.badCode"),
    "tablet.badPin": t(locale, "tablet.badPin"),
    "tablet.pinLocked": t(locale, "tablet.pinLocked"),
  };
  if (screen.status === "unlocked") {
    return <main className="kd-theme kid-space" ref={watchExpiry}>
      <div className="kid-space-layout">
        <KidHome key={`${screen.kid_id}:${screen.expires_at}`} scope={`${screen.kid_id}:${screen.expires_at}`}
          locale={locale} Runner={Runner} Town={Town}
          onUnauthorized={onUnauthorized} />
        {message && <p className="kd-form-error" role="alert">{messages[message]}</p>}
        <footer className="kid-tools">
          <LanguageSwitch locale={locale} change={change} />
          <button className="kd-button kid-secondary" disabled={busy} onClick={() => void lock()}>
            {t(locale, "tablet.lock")}
          </button>
        </footer>
      </div>
    </main>;
  }

  return (
    <main className="kd-theme kid-auth">
      <section className="kid-auth-card kd-form-stack">
        <LanguageSwitch locale={locale} change={change} />
        <h1 className="kd-display-heading">
          {pairing ? t(locale, "tablet.pairHeading") : t(locale, "tablet.kidHeading")}
        </h1>
        {message && <p className="kd-form-error" role="alert">{messages[message]}</p>}
        {screen.status === "unavailable" && <>
          <p role="alert">{t(locale, "tablet.error")}</p>
          <button className="kd-button" onClick={retry}>
            {t(locale, "onboarding.retry")}
          </button>
        </>}
        {screen.status === "locked" && !selected && !pairing && (
          <button className="kd-button" onClick={() => setSelected(true)}>
            <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 8a8 8 0 0 1 16 0Z" />
            </svg>{" "}{t(locale, "tablet.avatar")}
          </button>
        )}
        {(pairing || (screen.status === "locked" && selected)) && (
          <form onSubmit={submit} key={pairing ? "pair" : "unlock"}>
            <fieldset className="kd-fieldset kd-form-stack" disabled={busy}>
              <label className="kd-field kd-field-label">
                {pairing ? t(locale, "tablet.code") : t(locale, "tablet.pin")}
                <input className="kd-text-input" name="secret" type="password" autoComplete="off"
                  inputMode={pairing ? "text" : "numeric"} maxLength={pairing ? 128 : 4}
                  pattern={pairing ? undefined : "[0-9]{4}"} required />
              </label>
              <button className="kd-button">
                {pairing ? t(locale, "tablet.pair") : t(locale, "tablet.unlock")}
              </button>
            </fieldset>
          </form>
        )}
        {screen.status === "locked" && <button className="kd-button" disabled={busy} onClick={togglePairing}>
          {pairing ? t(locale, "tablet.back") : t(locale, "tablet.switch")}
        </button>}
      </section>
    </main>
  );
}
