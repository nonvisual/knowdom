import { useState } from "react";

import { RequestError } from "../../api/onboarding";
import { confirmWorksheet, discardWorksheet, readWorksheet, type Receipt, type Worksheet } from "../../api/worksheetReview";
import { t, type Locale } from "../../shared/i18n/messages";

export function WorksheetReview({ documentId, locale, token, onUnauthorized, onRetake }: {
  documentId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
  onRetake: () => void;
}) {
  const [document, setDocument] = useState<Worksheet>();
  const [receipt, setReceipt] = useState<Receipt>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [confirmKeys] = useState(() => new Map<number, string>());
  const [discardKey] = useState(() => crypto.randomUUID());
  const confirmed = receipt ?? document?.receipt;
  const revision = document?.draft_revision;
  const item = document?.draft?.items[0];
  const calculation = item && `${item.operands.join(" + ")} = ${item.observed_answer ?? "?"}`;
  const canConfirm = document?.draft?.coverage === "complete" && revision != null
    && item?.legibility === "clear" && item.observed_answer !== null
    && item.topic_id === "A4" && (item.observed_mark === "correct" || item.observed_mark === "incorrect");
  const marks = {
    correct: t(locale, "review.mark.correct"),
    incorrect: t(locale, "review.mark.incorrect"),
    uncertain: t(locale, "review.mark.uncertain"),
    unmarked: t(locale, "review.mark.unmarked"),
  };

  async function run(action: (access: string) => Promise<void>) {
    const access = token();
    if (!access) {
      onUnauthorized();
      return;
    }
    setBusy(true);
    setError(false);
    try {
      await action(access);
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) onUnauthorized();
      else setError(true);
    } finally {
      setBusy(false);
    }
  }

  if (confirmed) {
    return (
      <section className="kd-form-stack">
        <p role="status">{t(locale, "review.confirmed")}</p>
        <p>{t(locale, "review.nextPractice")} <time dateTime={confirmed.next_practice_date}>
          {new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" })
            .format(new Date(confirmed.next_practice_date))}
        </time></p>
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
          onClick={() => void run(async (access) => {
            const key = confirmKeys.get(revision) ?? crypto.randomUUID();
            confirmKeys.set(revision, key);
            setReceipt(await confirmWorksheet(access, documentId, key, revision));
          })}>{t(locale, "review.confirm")}</button>}
        <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={() => void run(async (access) => {
            setDocument(await readWorksheet(access, documentId));
          })}>{t(locale, "review.checkStatus")}</button>
        <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={() => void run(async (access) => {
            await discardWorksheet(access, documentId, discardKey);
            onRetake();
          })}>{t(locale, "review.discard")}</button>
      </div>
    </section>
  );
}
