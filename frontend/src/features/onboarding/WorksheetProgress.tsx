import type { Worksheet } from "../../api/worksheetReview";
import { t, type Locale } from "../../shared/i18n/messages";

export function WorksheetProgress({ worksheet, locale, busy, onRetry }: {
  worksheet?: Worksheet; locale: Locale; busy: boolean; onRetry: () => void;
}) {
  if (!worksheet) return <p role="status">{t(locale, "photo.checking")}</p>;
  if (worksheet.status === "awaiting_review") {
    return <p role="alert">{t(locale, "review.incompatible")}</p>;
  }
  if (worksheet.status !== "pending") {
    return <p role="alert">{t(locale, "review.unavailable")}</p>;
  }
  if (worksheet.photo_status === "extraction_failed") {
    return <>
      <p role="alert">{t(locale, "review.readFailed")}</p>
      <button type="button" className="kd-button" disabled={busy} onClick={onRetry}>
        {t(locale, "review.retryRead")}
      </button>
    </>;
  }
  const stage = worksheet.photo_status === "extracting" ? t(locale, "photo.reading")
    : worksheet.photo_status === "awaiting_retry" ? t(locale, "photo.retrying") : t(locale, "photo.queued");
  const remaining = worksheet.estimated_seconds - worksheet.elapsed_seconds;
  return <div className="worksheet-progress">
    <strong role="status">{stage}</strong>
    <progress aria-label={t(locale, "photo.progress")} max={worksheet.estimated_seconds}
      value={remaining > 0 ? worksheet.elapsed_seconds : undefined} />
    <span>{remaining > 0
      ? t(locale, "photo.estimate").replace("{seconds}", String(remaining))
      : t(locale, "photo.longer")}</span>
    <span>{t(locale, "photo.automatic")}</span>
  </div>;
}
