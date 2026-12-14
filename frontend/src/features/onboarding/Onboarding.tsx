import { use, useRef, useState, type FormEvent } from "react";

import {
  completeOnboarding, kingdomNames, readOnboarding, RequestError, signIn,
} from "../../api/onboarding";
import { t, type Locale } from "../../shared/i18n/messages";
import "../../shared/ui/theme.css";
import "../../shared/ui/forms.css";
import { KingdomArtwork } from "./KingdomArtwork";
import { TabletSetup } from "./TabletSetup";
import { WorksheetPhoto } from "./WorksheetPhoto";
import "./Onboarding.css";

const accessKey = "knowdom.synthetic.parent";
type Screen = Awaited<ReturnType<typeof readOnboarding>> | { status: "sign_in" | "unavailable" };
type FormError = "request" | "sign_in";

export async function restoreOnboarding(): Promise<Screen> {
  const token = sessionStorage.getItem(accessKey);
  if (!token) return { status: "sign_in" };
  try {
    return await readOnboarding(token);
  } catch (error) {
    if (error instanceof RequestError && error.status === 401) {
      sessionStorage.removeItem(accessKey);
      return { status: "sign_in" };
    }
    return { status: "unavailable" };
  }
}

export function Onboarding({ locale, initial }: { locale: Locale; initial: Promise<Screen> }) {
  const restored = use(initial);
  const [screen, setScreen] = useState(restored);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<FormError>();
  const retry = useRef<{ kingdomName: string; key: string }>(null);

  async function loadScreen() {
    setScreen(await restoreOnboarding());
  }

  function requireSignIn() {
    sessionStorage.removeItem(accessKey);
    setScreen({ status: "sign_in" });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(undefined);
    try {
      if (screen.status === "sign_in") {
        const token = await signIn({
          email: String(form.get("email")), password: String(form.get("password")),
        });
        sessionStorage.setItem(accessKey, token);
        await loadScreen();
      } else {
        const token = sessionStorage.getItem(accessKey);
        if (!token) {
          setScreen({ status: "sign_in" });
          return;
        }
        const kingdomName = String(form.get("kingdom"));
        if (retry.current?.kingdomName !== kingdomName) {
          retry.current = { kingdomName, key: crypto.randomUUID() };
        }
        setScreen(await completeOnboarding(token, {
          kingdom_name: kingdomName,
          consent: form.has("consent"),
          consent_version: 1,
        }, retry.current.key));
      }
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) {
        requireSignIn();
        setError("sign_in");
      } else if (failure instanceof RequestError && failure.status === 409) {
        await loadScreen();
      } else {
        setError("request");
      }
    } finally {
      setBusy(false);
    }
  }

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
                token={() => sessionStorage.getItem(accessKey)} onUnauthorized={requireSignIn} />
              <TabletSetup locale={locale} token={() => sessionStorage.getItem(accessKey)}
                onUnauthorized={requireSignIn} />
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
