import { t, type Locale } from "../../shared/i18n/messages";
import { useTabletSetup } from "./useTabletSetup";

type Props = { locale: Locale; token: () => string | null; onUnauthorized: () => void };

export function TabletSetup({ locale, token, onUnauthorized }: Props) {
  const { busy, pinReady, message, code, visible, setVisible, generate, save, copy } =
    useTabletSetup(token, onUnauthorized);
  const messages = {
    "tablet.pinReady": t(locale, "tablet.pinReady"),
    "tablet.pinExists": t(locale, "tablet.pinExists"),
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
      <p><button className="kd-button" disabled={busy} onClick={generate}>{t(locale, "tablet.generate")}</button></p>
      {code && <>
        <p>{t(locale, "tablet.codeReady")}</p>
        <p>{t(locale, "tablet.codeHelp")}</p>
        <button className="kd-button" onClick={() => void copy(code)}>{t(locale, "tablet.copy")}</button>
        {" "}
        <button className="kd-button" onClick={() => setVisible(!visible)}>
          {visible ? t(locale, "tablet.hide") : t(locale, "tablet.show")}
        </button>
        {visible && <p><code style={{ overflowWrap: "anywhere" }}>{code}</code></p>}
      </>}
      {message && <p role="status">{messages[message]}</p>}
      {import.meta.env.MODE !== "home-trial-parent" &&
        <a href={`/kid?lang=${locale}`} target="_blank" rel="noopener">{t(locale, "tablet.open")}</a>}
    </details>
  );
}
