import type { KidHomeView } from "../../api/firstMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { useKidHome } from "./useKidHome";

export function KidHome({ locale, initial, onUnauthorized }: {
  locale: Locale;
  initial: KidHomeView | undefined;
  onUnauthorized: () => void;
}) {
  const { view, busy, error, update } = useKidHome(initial, onUnauthorized);

  return (
    <div className="kd-form-stack">
      {view && <p>{t(locale, "practice.balance")} {view.balance}</p>}
      {view?.status === "waiting_for_confirmation" && <p>{t(locale, "practice.waiting")}</p>}
      {view?.status === "ready" && <button className="kd-button" disabled={busy}
        onClick={() => void update(true)}>{t(locale, "practice.start")}</button>}
      {view?.mission && <p>{t(locale, "practice.saved")} {view.mission.blocks[0].exercise_ids.length}</p>}
      {error && <p role="alert">{t(locale, "practice.error")}</p>}
      {(!view || view.status === "waiting_for_confirmation") &&
        <button className="kd-button" disabled={busy} onClick={() => void update(false)}>
          {t(locale, "practice.refresh")}
        </button>}
    </div>
  );
}
