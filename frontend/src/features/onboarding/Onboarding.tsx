import { use, useRef, useState, type FormEvent } from "react";

import {
  completeOnboarding, kingdomNames, readOnboarding, RequestError, signIn,
} from "../../api/onboarding";
import { t, type Locale } from "../../shared/i18n/messages";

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
        sessionStorage.removeItem(accessKey);
        setScreen({ status: "sign_in" });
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

  if (screen.status === "unavailable") {
    return <main>
      <p role="alert">{t(locale, "onboarding.error")}</p>
      <button onClick={loadScreen}>{t(locale, "onboarding.retry")}</button>
    </main>;
  }
  if (screen.status === "photo_prompt") {
    return <main>
      <h1>{t(locale, "onboarding.photoHeading")}</h1>
      <p>{names[screen.kingdom_name]}</p>
      <p>{t(locale, "onboarding.photoInstructions")}</p>
    </main>;
  }
  return <main>
    <h1>{screen.status === "sign_in" ? t(locale, "onboarding.loginHeading") : t(locale, "onboarding.heading")}</h1>
    {error && <p role="alert">{error === "sign_in" ? t(locale, "onboarding.loginError") : t(locale, "onboarding.error")}</p>}
    {screen.status === "sign_in" ? (
      <form key="sign-in" onSubmit={submit}>
        <fieldset disabled={busy}>
          <p><label>
            {t(locale, "onboarding.email")}
            <input name="email" type="email" required autoComplete="username" />
          </label></p>
          <p><label>
            {t(locale, "onboarding.password")}
            <input name="password" type="password" required autoComplete="current-password" />
          </label></p>
          <button>{t(locale, "onboarding.signIn")}</button>
        </fieldset>
      </form>
    ) : (
      <form key="profile" onSubmit={submit}>
        <fieldset disabled={busy}>
          <p><label>
            {t(locale, "onboarding.kingdomName")}
            <select name="kingdom" defaultValue="" required>
              <option value="" disabled>{t(locale, "onboarding.chooseName")}</option>
              {kingdomNames.map((name) => (
                <option key={name} value={name}>{names[name]}</option>
              ))}
            </select>
          </label></p>
          <p><label><input name="consent" type="checkbox" required />{t(locale, "onboarding.consentV1")}</label></p>
          <button>{t(locale, "onboarding.create")}</button>
        </fieldset>
      </form>
    )}
  </main>;
}
