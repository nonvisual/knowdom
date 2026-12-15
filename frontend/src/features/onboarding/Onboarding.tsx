import { LanguageSwitch, useLanguage } from "../../shared/i18n/LanguageSwitch";
import { t, type Locale } from "../../shared/i18n/messages";
import "../../shared/ui/theme.css";
import "../../shared/ui/forms.css";
import { KingdomArtwork } from "./KingdomArtwork";
import { TabletSetup } from "./TabletSetup";
import { WorksheetPhoto } from "./WorksheetPhoto";
import "./Onboarding.css";
import { restoreOnboarding, useOnboarding } from "./useOnboarding";

export { restoreOnboarding };

export function Onboarding({ locale: initialLocale, initial }: {
  locale: Locale; initial: ReturnType<typeof restoreOnboarding>;
}) {
  const { locale, change } = useLanguage(initialLocale);
  const { screen, busy, error, submit, loadScreen, requireSignIn, kingdomNames, token } = useOnboarding(initial);
  const names: Record<typeof kingdomNames[number], string> = {
    "amber-castle": t(locale, "onboarding.name.amber-castle"),
    cloudwood: t(locale, "onboarding.name.cloudwood"),
    "silver-grove": t(locale, "onboarding.name.silver-grove"),
  };
  const steps = [
    t(locale, "onboarding.stepAccount"),
    t(locale, "onboarding.stepKingdom"),
    t(locale, "onboarding.stepPhoto"),
  ];
  const step = screen.status === "photo_prompt" ? 2 : screen.status === "pending" ? 1 : 0;
  const heading = {
    sign_in: t(locale, "onboarding.loginHeading"),
    pending: t(locale, "onboarding.heading"),
    photo_prompt: t(locale, "onboarding.photoHeading"),
    unavailable: t(locale, "onboarding.unavailableHeading"),
  }[screen.status];

  return (
    <main className="kd-theme onboarding">
      <div className="onboarding-shell">
        <div className="onboarding-landscape">
          <div className="onboarding-brand">
            <svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">
              <path d="M3 25V9l6 4 7-8 7 8 6-4v16Z" fill="none" stroke="currentColor"
                strokeWidth="2" strokeLinejoin="round" />
              <path d="M10 20h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
            <span>{t(locale, "onboarding.brand")}</span>
          </div>
          <KingdomArtwork />
        </div>
        <section className="onboarding-content" aria-labelledby="onboarding-title">
          <LanguageSwitch locale={locale} change={change} />
          <ol className="onboarding-progress" aria-label={t(locale, "onboarding.progress")}>
            {steps.map((label, index) => (
              <li key={label} aria-current={index === step ? "step" : undefined}
                data-complete={index < step}>
                <span aria-hidden="true">{index + 1}</span>{label}
              </li>
            ))}
          </ol>
          <div className="onboarding-intro">
            <span className="kd-badge">{t(locale, "onboarding.testMode")}</span>
            <h1 className="kd-display-heading" id="onboarding-title">{heading}</h1>
            {screen.status === "sign_in" && <p>{t(locale, "onboarding.loginIntro")}</p>}
            {screen.status === "pending" && <p>{t(locale, "onboarding.profileIntro")}</p>}
          </div>
          {error && (
            <p className="kd-form-error" role="alert">
              {error === "sign_in" ? t(locale, "onboarding.loginError") : t(locale, "onboarding.error")}
            </p>
          )}
          {screen.status === "unavailable" && (
            <>
              <p className="kd-form-error" role="alert">{t(locale, "onboarding.error")}</p>
              <button className="kd-button onboarding-action" onClick={loadScreen}>
                {t(locale, "onboarding.retry")}
              </button>
            </>
          )}
          {screen.status === "sign_in" && (
            <form key="sign-in" onSubmit={submit}>
              <fieldset className="kd-fieldset kd-form-stack" disabled={busy}>
                <label className="kd-field kd-field-label">
                  {t(locale, "onboarding.email")}
                  <input className="kd-text-input" name="email" type="email" required autoComplete="username" />
                </label>
                <label className="kd-field kd-field-label">
                  {t(locale, "onboarding.password")}
                  <input className="kd-text-input" name="password" type="password" required autoComplete="current-password" />
                </label>
                <button className="kd-button onboarding-action">{t(locale, "onboarding.signIn")}</button>
              </fieldset>
            </form>
          )}
          {screen.status === "pending" && (
            <form key="profile" onSubmit={submit}>
              <fieldset className="kd-fieldset kd-form-stack" disabled={busy}>
                <fieldset className="kd-fieldset onboarding-names">
                  <legend className="kd-field-label">{t(locale, "onboarding.kingdomName")}</legend>
                  {kingdomNames.map((name) => (
                    <label className="kd-choice-card onboarding-name" key={name}>
                      <input className="kd-check-control" type="radio" name="kingdom" value={name} required />
                      <span className={`onboarding-name-mark ${name}`} aria-hidden="true" />
                      <span>{names[name]}</span>
                    </label>
                  ))}
                </fieldset>
                <label className="kd-panel-subtle onboarding-consent">
                  <input className="kd-check-control" name="consent" type="checkbox" required />
                  <span>{t(locale, "onboarding.consentV1")}</span>
                </label>
                <button className="kd-button onboarding-action">{t(locale, "onboarding.create")}</button>
              </fieldset>
            </form>
          )}
          {screen.status === "photo_prompt" && (
            <div className="onboarding-photo">
              <span className="onboarding-kingdom">{names[screen.kingdom_name]}</span>
              <div className="kd-panel-subtle onboarding-photo-note">
                <svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">
                  <path d="M10 5h12l5 5v17H10ZM22 5v6h5M14 16h9m-9 4h9m-9 4h6M5 5v22"
                    fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"
                    strokeLinejoin="round" />
                </svg>
                <p>{t(locale, "onboarding.photoInstructions")}</p>
              </div>
              <WorksheetPhoto locale={locale} kidId={screen.kid_id}
                token={token} onUnauthorized={requireSignIn} />
              <TabletSetup locale={locale} token={token}
                onUnauthorized={requireSignIn} />
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
