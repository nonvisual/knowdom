import { useState } from "react";

import type { Worksheet } from "../../api/worksheetReview";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatMathNumber, formatMissingAddend, neighbourLabel, signs } from "../../shared/mathNotation";
import { WorksheetTopics } from "./PracticeFocus";
import { PracticeResult } from "./PracticeResult";
import type { PracticeFocus } from "./usePracticeFocus";
import { useWorksheetReview } from "./useWorksheetReview";
import { WorksheetProgress } from "./WorksheetProgress";

function IndividualAnswers({ document, locale, excluded, busy, toggle, canConfirm }: {
  document: Worksheet;
  locale: Locale;
  excluded: number[];
  busy: boolean;
  toggle: (ordinal: number) => void;
  canConfirm: boolean;
}) {
  const items = document.draft?.items ?? [];
  const heading = items.length > 1 ? `${t(locale, "review.multiple")} (${items.length})` : t(locale, "review.title");
  const signStatus = {
    blank: t(locale, "review.signBlank"),
    ambiguous: t(locale, "review.signAmbiguous"),
    unreadable: t(locale, "review.signUnreadable"),
  };
  function calculation(item: typeof items[number]) {
    if (item.kind === "excluded") return t(locale, "review.unsupported");
    if (item.kind === "compare_natural") {
      return formatComparison(item.left, item.right, item.observed_sign ?? undefined);
    }
    if (item.kind === "neighbouring_multiples") {
      const observed = [item.observed_left, item.target, item.observed_right]
        .map((value) => value === null ? "?" : formatMathNumber(value));
      return `${neighbourLabel(locale, item.step)}: ${observed.join(" · ")}`;
    }
    if (item.blank_position !== "result") return formatMissingAddend(item.operands, item.blank_position);
    return `${item.operands.join(` ${signs[item.operation]} `)} = ${item.observed_answer ?? "□"}`;
  }
  const marks = {
    correct: t(locale, "review.mark.correct"),
    incorrect: t(locale, "review.mark.incorrect"),
    uncertain: t(locale, "review.mark.uncertain"),
    unmarked: t(locale, "review.mark.unmarked"),
  };
  const checks = new Map(document.arithmetic_checks.map((check) => [check.ordinal, check]));
  function arithmeticFeedback(item: typeof items[number]) {
    if (item.kind !== undefined || item.blank_position === "result") return null;
    const check = checks.get(item.ordinal);
    return <>
      {item.observed_answer !== null && <span>{t(locale, "review.written")} {item.observed_answer}</span>}
      {check && <span>{check.verdict === "incorrect" ? t(locale, "review.mathIncorrect") : t(locale, "review.mathCorrect")}
        {" "}{t(locale, "review.expected")} {formatMathNumber(check.expected_answer)}</span>}
    </>;
  }
  function coverageWarning() {
    const draft = document.draft;
    if (draft?.coverage !== "incomplete") return null;
    if (!document.coverage_allows_confirmation) return t(locale, "review.coverageUncertain");
    if (draft.schema_version !== "vision-extraction.v3") return t(locale, "review.partial");
    if (draft.issues.includes("missing_item")) return t(locale, "review.coverageAdvisory");
    if (draft.issues.every((issue) => issue === "uncertain_mark")) return t(locale, "review.markAdvisory");
    return t(locale, "review.rowsSkipped");
  }
  const warning = coverageWarning();
  return <>
    <h2>{heading}</h2>
    {warning && <p role="alert">{warning}</p>}
    <ol className="worksheet-rows">
      {items.map((item, index) => <li key={index}>
        <strong>{calculation(item)}</strong>
        {arithmeticFeedback(item)}
        {item.kind === "compare_natural" && item.sign_status !== "visible"
          && <span>{signStatus[item.sign_status]}</span>}
        {item.kind === "neighbouring_multiples" && <>
          {(item.target === 0 || item.target >= 10_000) && <span>{t(locale, "neighbours.outside")}</span>}
          {(item.observed_left === null || item.observed_right === null)
            && <span>{t(locale, "neighbours.incomplete")}</span>}
        </>}
        {item.kind !== "excluded" && <span>{marks[item.observed_mark]}</span>}
        {document.conflicts.includes(item.ordinal) && <span>{t(locale, "review.conflict")}</span>}
        {document.usable.includes(item.ordinal) ? <label>
          <input type="checkbox" checked={excluded.includes(item.ordinal)} disabled={busy}
            onChange={() => toggle(item.ordinal)} />
          {t(locale, "review.exclude")}
        </label> : <span>{t(locale, "review.skipped")}</span>}
      </li>)}
    </ol>
    {document.coverage_allows_confirmation &&
      <p>{canConfirm ? t(locale, "review.check") : t(locale, "review.incomplete")}</p>}
  </>;
}

export function WorksheetReview({ documentId, locale, token, onUnauthorized, onRetake, focus }: {
  documentId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
  onRetake: () => void;
  focus: PracticeFocus;
}) {
  const [detailed, setDetailed] = useState(false);
  const { document, confirmed, excluded, toggle, canConfirm, busy: reviewBusy, error, confirm, refresh, discard, retry } =
    useWorksheetReview(documentId, token, onUnauthorized, onRetake);
  const busy = reviewBusy || focus.mutation.isPending;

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
          {detailed
            ? <IndividualAnswers document={document} locale={locale} excluded={excluded}
              toggle={toggle} canConfirm={canConfirm} busy={busy} />
            : <WorksheetTopics key={document.draft_revision} document={document} locale={locale}
              focus={focus} busy={busy} onReview={() => setDetailed(true)} />}
        </>
      ) : (
        !error && <WorksheetProgress worksheet={document} locale={locale} busy={busy} onRetry={retry} />
      )}
      <div className="worksheet-actions">
        {detailed && canConfirm && <button type="button" className="kd-button" disabled={busy}
          onClick={confirm}>{t(locale, "review.confirm")}</button>}
        {error && <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={refresh}>{t(locale, "review.checkStatus")}</button>}
        {detailed && document?.draft && <button type="button" className="kd-button worksheet-secondary"
          disabled={busy} onClick={() => setDetailed(false)}>{t(locale, "focus.backToTopics")}</button>}
        <button type="button" className="kd-button worksheet-secondary" disabled={busy}
          onClick={discard}>{t(locale, "review.discard")}</button>
      </div>
    </section>
  );
}
