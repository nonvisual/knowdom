import { use, useRef, useState, type FormEvent } from "react";

import {
  completeOnboarding, kingdomNames, readOnboarding, RequestError, signIn,
} from "../../api/onboarding";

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

export function useOnboarding(initial: Promise<Screen>) {
  const restored = use(initial);
  const [screen, setScreen] = useState(restored);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<FormError>();
  const [offerSchoolwork, setOfferSchoolwork] = useState(false);
  const retry = useRef<{ kingdomName: string; key: string }>(null);

  async function loadScreen() {
    setScreen(await restoreOnboarding());
  }

  function requireSignIn() {
    sessionStorage.removeItem(accessKey);
    setOfferSchoolwork(false);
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
        setOfferSchoolwork(true);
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

  return { screen, busy, error, submit, loadScreen, requireSignIn, kingdomNames, offerSchoolwork,
    token: () => sessionStorage.getItem(accessKey) };
}
