import { t } from "../../shared/i18n/messages";
import { PracticeFocusSetting } from "./PracticeFocus";
import { worksheetImageTypes } from "./prepareWorksheet";
import type { Parent } from "./useParentHistory";
import { usePracticeFocus } from "./usePracticeFocus";
import { useWorksheetPhoto } from "./useWorksheetPhoto";
import { WorksheetReview } from "./WorksheetReview";
import "./WorksheetPhoto.css";

export function WorksheetPhoto(parent: Parent) {
  const { locale, kidId, token, onUnauthorized } = parent;
  const { stage, documentId, candidate, approved, setApproved, error, clear, finishFocus, select, submit } =
    useWorksheetPhoto(kidId, token, onUnauthorized);
  const focus = usePracticeFocus(parent, finishFocus);
  const errors = {
    "photo.invalid": t(locale, "photo.invalid"),
    "photo.uploadError": t(locale, "photo.uploadError"),
    "photo.duplicate": t(locale, "photo.duplicate"),
  };

  return (
    <div className="worksheet-photo kd-form-stack">
      <PracticeFocusSetting locale={locale} focus={focus} worksheetBusy={stage === "sending"} />
      {error && <p className="kd-form-error" role="alert">{errors[error]}</p>}
      {stage === "choose" && (
        <>
          <p>{t(locale, "onboarding.photoInstructions")}</p>
          <label className="kd-field kd-field-label">
            {t(locale, "photo.choose")}
            <input type="file" accept={worksheetImageTypes.join(",")} capture="environment"
              onChange={select} />
          </label>
        </>
      )}
      {stage === "preparing" && <p role="status">{t(locale, "photo.preparing")}</p>}
      {candidate && (
        <form onSubmit={submit}>
          <fieldset className="kd-fieldset kd-form-stack" disabled={stage === "sending"}>
            <p>{t(locale, "photo.review")}</p>
            <img className="worksheet-preview" src={candidate.preview}
              alt={t(locale, "photo.preview")} />
            <label className="kd-panel-subtle onboarding-consent">
              <input className="kd-check-control" type="checkbox" required checked={approved}
                onChange={(event) => setApproved(event.currentTarget.checked)} />
              <span>{t(locale, "photo.attest")}</span>
            </label>
            <div className="worksheet-actions">
              <button className="kd-button" disabled={!approved}>
                {t(locale, "photo.upload")}
              </button>
              <button type="button" className="kd-button worksheet-secondary" onClick={() => clear("choose")}>
                {t(locale, "photo.retake")}
              </button>
              <button type="button" className="kd-button worksheet-secondary" onClick={() => clear("stopped")}>
                {t(locale, "photo.stop")}
              </button>
            </div>
          </fieldset>
        </form>
      )}
      {stage === "sending" && <p role="status">{t(locale, "photo.sending")}</p>}
      {stage === "stopped" && (
        <>
          <p role="status">{t(locale, "photo.stopped")}</p>
          <button type="button" className="kd-button" onClick={() => clear("choose")}>
            {t(locale, "photo.restart")}
          </button>
        </>
      )}
      {stage === "queued" && documentId && <WorksheetReview key={documentId} documentId={documentId}
        locale={locale} token={token} onUnauthorized={onUnauthorized} focus={focus}
        onRetake={() => { focus.mutation.reset(); clear("choose"); }} />}
    </div>
  );
}
