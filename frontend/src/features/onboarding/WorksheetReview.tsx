import { t, type Locale } from "../../shared/i18n/messages";
import { PracticeResult } from "./PracticeResult";
import { useWorksheetReview } from "./useWorksheetReview";

export function WorksheetReview({ documentId, locale, token, onUnauthorized, onRetake }: {
  documentId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
  onRetake: () => void;
}) {
  const { document, confirmed, item, canConfirm, busy, error, confirm, refresh, discard } =
    useWorksheetReview(documentId, token, onUnauthorized, onRetake);
  const calculation = item && `${item.operands.join(" + ")} = ${item.observed_answer ?? "?"}`;
  const marks = {
    correct: t(locale, "review.mark.correct"),
    incorrect: t(locale, "review.mark.incorrect"),
    uncertain: t(locale, "review.mark.uncertain"),
    unmarked: t(locale, "review.mark.unmarked"),
  };

  if (confirmed) {
    return (
      <section className="kd-form-stack">
        <p role="status">{t(locale, "review.confirmed")}</p>
        <p>{t(locale, "review.nextPractice")} <time dateTime={confirmed.next_practice_date}>
          {new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" })
            .format(new Date(confirmed.next_practice_date))}
        </time></p>
        <PracticeResult documentId={documentId} locale={locale} token={token}
          onUnauthorized={onUnauthorized} />
      </section>
    );
  }

  return (
    <section className="kd-form-stack" aria-busy={busy}>
      {error && <p className="kd-form-error" role="alert">{t(locale, "review.error")}</p>}
      {document?.draft ? (
        <>
          <h2>{t(locale, "review.title")}</h2>
          {calculation && <p>{calculation}</p>}
          {item && <p>{marks[item.observed_mark]}</p>}
          <p>{canConfirm ? t(locale, "review.check") : t(locale, "review.incomplete")}</p>
        </>
      ) : (
        <p role="status">{document?.status === "discarded" || document?.photo_status === "extraction_failed"
          ? t(locale, "review.unavailable") : t(locale, "photo.queued")}</p>
      )}
      <div className="worksheet-actions">
        {canConfirm && <button type="button" className="kd-button" disabled={busy}
          onClick={confirm}>{t(locale, "review.confirm")}</button>}
        <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={refresh}>{t(locale, "review.checkStatus")}</button>
        <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={discard}>{t(locale, "review.discard")}</button>
      </div>
    </section>
  );
}
