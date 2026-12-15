import { t, type Locale } from "../../shared/i18n/messages";
import { signs } from "../../shared/mathNotation";
import { PracticeResult } from "./PracticeResult";
import { useWorksheetReview } from "./useWorksheetReview";
import { WorksheetProgress } from "./WorksheetProgress";

export function WorksheetReview({ documentId, locale, token, onUnauthorized, onRetake }: {
  documentId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
  onRetake: () => void;
}) {
  const { document, confirmed, items, excluded, toggle, canConfirm, busy, error, confirm, refresh, discard } =
    useWorksheetReview(documentId, token, onUnauthorized, onRetake);
  const heading = items.length > 1 ? `${t(locale, "review.multiple")} (${items.length})` : t(locale, "review.title");
  function calculation(item: typeof items[number]) {
    return `${item.operands.join(` ${signs[item.operation]} `)} = ${item.observed_answer ?? "?"}`;
  }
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
        <button type="button" className="kd-button worksheet-secondary" onClick={onRetake}>
          {t(locale, "review.another")}
        </button>
      </section>
    );
  }

  return (
    <section className="kd-form-stack" aria-busy={busy}>
      {error && <p className="kd-form-error" role="alert">{t(locale, "review.error")}</p>}
      {document?.draft ? (
        <>
          <strong className="worksheet-ready" role="status">{t(locale, "photo.ready")}</strong>
          <h2>{heading}</h2>
          {document.draft.coverage === "incomplete" && <p role="alert">{t(locale, "review.partial")}</p>}
          <ol className="worksheet-rows">
            {items.map((item, index) => <li key={index}>
              <strong>{calculation(item)}</strong>
              <span>{marks[item.observed_mark]}</span>
              {document.conflicts.includes(item.ordinal) && <span>{t(locale, "review.conflict")}</span>}
              {document.usable.includes(item.ordinal) ? <label>
                <input type="checkbox" checked={excluded.includes(item.ordinal)} disabled={busy}
                  onChange={() => toggle(item.ordinal)} />
                {t(locale, "review.exclude")}
              </label> : <span>{t(locale, "review.skipped")}</span>}
            </li>)}
          </ol>
          <p>{canConfirm ? t(locale, "review.check") : t(locale, "review.incomplete")}</p>
        </>
      ) : (
        !error && <WorksheetProgress worksheet={document} locale={locale} />
      )}
      <div className="worksheet-actions">
        {canConfirm && <button type="button" className="kd-button" disabled={busy}
          onClick={confirm}>{t(locale, "review.confirm")}</button>}
        {error && <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={refresh}>{t(locale, "review.checkStatus")}</button>}
        <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={discard}>{t(locale, "review.discard")}</button>
      </div>
    </section>
  );
}
