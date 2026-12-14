import { useState, type ChangeEvent, type FormEvent } from "react";

import { RequestError } from "../../api/onboarding";
import { uploadApprovedPhoto } from "../../api/photoUpload";
import { t, type Locale } from "../../shared/i18n/messages";
import { prepareWorksheet, worksheetImageTypes } from "./prepareWorksheet";
import { WorksheetReview } from "./WorksheetReview";
import "./WorksheetPhoto.css";

type Candidate = Awaited<ReturnType<typeof prepareWorksheet>>;
type Stage = "choose" | "preparing" | "preview" | "sending" | "stopped" | "queued";

export function WorksheetPhoto({ locale, kidId, token, onUnauthorized }: {
  locale: Locale;
  kidId: string;
  token: () => string | null;
  onUnauthorized: () => void;
}) {
  const documentKey = `knowdom.worksheet.${kidId}`;
  const [documentId, setDocumentId] = useState(() => sessionStorage.getItem(documentKey));
  const [stage, setStage] = useState<Stage>(documentId ? "queued" : "choose");
  const [candidate, setCandidate] = useState<Candidate>();
  const [approved, setApproved] = useState(false);
  const [error, setError] = useState<"photo.invalid" | "photo.uploadError" | "photo.duplicate">();
  const errors = {
    "photo.invalid": t(locale, "photo.invalid"),
    "photo.uploadError": t(locale, "photo.uploadError"),
    "photo.duplicate": t(locale, "photo.duplicate"),
  };

  function clear(next: "choose" | "stopped" | "queued") {
    if (next !== "queued") {
      sessionStorage.removeItem(documentKey);
      setDocumentId(null);
    }
    setCandidate(undefined);
    setApproved(false);
    setError(undefined);
    setStage(next);
  }

  async function select(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    if (!file || stage !== "choose") return;
    setStage("preparing");
    setError(undefined);
    try {
      setCandidate(await prepareWorksheet(file));
      setStage("preview");
    } catch {
      setError("photo.invalid");
      setStage("choose");
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (stage !== "preview" || !candidate || !approved) return;
    const access = token();
    if (!access) {
      onUnauthorized();
      return;
    }
    setStage("sending");
    setError(undefined);
    try {
      const upload = await uploadApprovedPhoto(access, kidId, candidate);
      sessionStorage.setItem(documentKey, upload.document_id);
      setDocumentId(upload.document_id);
      clear("queued");
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) {
        onUnauthorized();
        return;
      }
      setError(failure instanceof RequestError && failure.code === "duplicate_photo"
        ? "photo.duplicate" : "photo.uploadError");
      setStage("preview");
    }
  }

  return (
    <div className="worksheet-photo kd-form-stack">
      {error && <p className="kd-form-error" role="alert">{errors[error]}</p>}
      {stage === "choose" && (
        <label className="kd-field kd-field-label">
          {t(locale, "photo.choose")}
          <input type="file" accept={worksheetImageTypes.join(",")} capture="environment"
            onChange={select} />
        </label>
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
      {stage === "queued" && documentId && <WorksheetReview documentId={documentId}
        locale={locale} token={token} onUnauthorized={onUnauthorized} onRetake={() => clear("choose")} />}
    </div>
  );
}
