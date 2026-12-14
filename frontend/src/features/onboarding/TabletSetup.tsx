import { useState, type FormEvent } from "react";

import { issuePairing, setupPin } from "../../api/kidAuth";
import { RequestError } from "../../api/onboarding";
import { t, type Locale } from "../../shared/i18n/messages";

type Props = { locale: Locale; token: () => string | null; onUnauthorized: () => void };
type Message =
  | "tablet.pinReady" | "tablet.setFirst" | "tablet.copied" | "tablet.error" | "tablet.pinMismatch";

export function TabletSetup({ locale, token, onUnauthorized }: Props) {
  const [busy, setBusy] = useState(false);
  const [pinReady, setPinReady] = useState(false);
  const [message, setMessage] = useState<Message>();
  const [code, setCode] = useState<string>();
  const [visible, setVisible] = useState(false);

  async function run(action: (access: string) => Promise<void>) {
    const access = token();
    if (!access) {
      onUnauthorized();
      return;
    }
    setBusy(true);
    setMessage(undefined);
    try {
      await action(access);
    } catch (error) {
      if (error instanceof RequestError && error.status === 401) onUnauthorized();
      else if (error instanceof RequestError && error.code === "pin_already_set") {
        setPinReady(true);
        setMessage("tablet.pinReady");
      } else if (error instanceof RequestError && error.status === 404) setMessage("tablet.setFirst");
      else setMessage("tablet.error");
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const pin = String(data.get("pin"));
    if (pin !== data.get("confirmation")) {
      setMessage("tablet.pinMismatch");
      return;
    }
    form.reset();
    void run(async (access) => {
      await setupPin(access, { pin });
      setPinReady(true);
      setMessage("tablet.pinReady");
    });
  }

  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setMessage("tablet.copied");
    } catch {
      setVisible(true);
    }
  }

  const messages = {
    "tablet.pinReady": t(locale, "tablet.pinReady"),
    "tablet.setFirst": t(locale, "tablet.setFirst"),
    "tablet.copied": t(locale, "tablet.copied"),
    "tablet.error": t(locale, "tablet.error"),
    "tablet.pinMismatch": t(locale, "tablet.pinMismatch"),
  };
  return (
    <details>
      <summary>{t(locale, "tablet.setup")}</summary>
      <p>{t(locale, "tablet.instructions")}</p>
      {!pinReady && <form onSubmit={save}>
        <fieldset className="kd-fieldset kd-form-stack" disabled={busy}>
          <label className="kd-field kd-field-label">
            {t(locale, "tablet.pin")}
            <input className="kd-text-input" name="pin" type="password" inputMode="numeric"
              maxLength={4} pattern="[0-9]{4}" required autoComplete="off" />
          </label>
          <label className="kd-field kd-field-label">
            {t(locale, "tablet.confirmPin")}
            <input className="kd-text-input" name="confirmation" type="password" inputMode="numeric"
              maxLength={4} pattern="[0-9]{4}" required autoComplete="off" />
          </label>
          <button className="kd-button">{t(locale, "tablet.savePin")}</button>
        </fieldset>
      </form>}
      <p><button className="kd-button" disabled={busy} onClick={() => void run(async (access) => {
        setVisible(false);
        setCode(undefined);
        setCode(await issuePairing(access));
        setPinReady(true);
      })}>{t(locale, "tablet.generate")}</button></p>
      {code && <>
        <p>{t(locale, "tablet.codeReady")}</p>
        <button className="kd-button" onClick={() => void copy(code)}>{t(locale, "tablet.copy")}</button>
        {" "}
        <button className="kd-button" onClick={() => setVisible(!visible)}>
          {visible ? t(locale, "tablet.hide") : t(locale, "tablet.show")}
        </button>
        {visible && <p><code style={{ overflowWrap: "anywhere" }}>{code}</code></p>}
      </>}
      {message && <p role="status">{messages[message]}</p>}
      <a href="/kid" target="_blank" rel="noopener">{t(locale, "tablet.open")}</a>
    </details>
  );
}
