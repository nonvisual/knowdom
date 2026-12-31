import { useState } from "react";

import type { Worksheet } from "../../api/worksheetReview";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatMathNumber, formatMissingAddend, neighbourLabel, signs } from "../../shared/mathNotation";
import { WorksheetTopics } from "./PracticeFocus";
import { SplitTask } from "./ParentSplitDivision";
import { PracticeResult } from "./PracticeResult";
import { splitLayout } from "./splitPresentation";
import type { PracticeFocus } from "./usePracticeFocus";
import { useWorksheetReview } from "./useWorksheetReview";
import { WorksheetProgress } from "./WorksheetProgress";

type Draft = NonNullable<Worksheet["draft"]>;
type Row = Draft["items"][number];

function skipReason(item: Row, mixed: boolean, locale: Locale) {
  if (item.kind === "excluded") {
    // The reader also uses unsupported_layout when it can't read or match a row.
    return item.reason === "unmapped_item" ? t(locale, "review.skippedUnsupported") : t(locale, "review.skippedAmbiguous");
  }
  if (item.kind === "neighbouring_multiples" && item.step === null) return t(locale, "review.skippedWithDetail");
  if (mixed && item.topic_id === null) return t(locale, "review.skippedUnsupported");
  if (item.kind === splitLayout && [item.observed_left, item.observed_right, item.observed_total].includes(null)) {
    return t(locale, "review.splitIncomplete");
  }
  if ((item.kind === "compare_natural" && item.sign_status !== "visible")
    || (item.kind === "neighbouring_multiples" && (item.observed_left === null || item.observed_right === null))) {
    return t(locale, "review.skippedWithDetail");
  }
  if (item.kind === undefined) {
    if (item.observed_answer === null) return t(locale, "review.skippedMissingAnswer");
    if (item.legibility === "uncertain") return t(locale, "review.skippedUnclearAnswer");
    if (!mixed && item.observed_mark === "uncertain") return t(locale, "review.skippedWithDetail");
  }
  return t(locale, "review.skippedAmbiguous");
}

function ReviewGaps({ draft, document, locale }: { draft: Draft; document: Worksheet; locale: Locale }) {
  if (!document.usable.length) {
    const advice = !document.coverage_allows_confirmation ? t(locale, "review.coverageUncertain")
      : document.topics.length ? t(locale, "review.useTopics")
      : t(locale, "review.retakeAdvice");
    return <>
      {draft.issues.includes("missing_item") && <p role="alert">{t(locale, "review.coverageAdvisory")}</p>}
      <p>{advice}</p>
    </>;
  }
  const mayBeMissing = draft.issues.includes("missing_item");
  const uncertainMark = draft.issues.includes("uncertain_mark");
  const skipped = draft.items.some((item) => !document.usable.includes(item.ordinal));
  const otherGaps = draft.issues.some((issue) => issue !== "missing_item" && issue !== "uncertain_mark");
  return <>
    {(mayBeMissing || uncertainMark || skipped || otherGaps || !document.coverage_allows_confirmation) && <div role="alert">
      {mayBeMissing && <p>{t(locale, "review.coverageAdvisory")}</p>}
      {!document.coverage_allows_confirmation && <p>{t(locale, "review.coverageUncertain")}</p>}
      {otherGaps && !mayBeMissing && <p>{t(locale, "review.partial")}</p>}
      {uncertainMark && <p>{t(locale, "review.markAdvisory")}</p>}
      {(skipped || otherGaps || mayBeMissing) && <p>{t(locale, "review.rowsSkipped")}</p>}
    </div>}
  </>;
}

function IndividualAnswers({ document, locale, excluded, busy, toggle, canConfirm }: {
  document: Worksheet;
  locale: Locale;
  excluded: number[];
  busy: boolean;
  toggle: (ordinal: number) => void;
  canConfirm: boolean;
}) {
  const draft = document.draft;
  const items = draft?.items ?? [];
  const heading = items.length > 1 ? `${t(locale, "review.multiple")} (${items.length})` : t(locale, "review.title");
  const signStatus = {
    blank: t(locale, "review.signBlank"),
    ambiguous: t(locale, "review.signAmbiguous"),
    unreadable: t(locale, "review.signUnreadable"),
  };
  function calculation(item: Row) {
    if (item.kind === "excluded") return t(locale, "review.uncheckedTask");
    if (item.kind === "compare_natural") {
      return formatComparison(item.left, item.right, item.observed_sign ?? undefined);
    }
    if (item.kind === "neighbouring_multiples") {
      const observed = [item.observed_left, item.target, item.observed_right]
        .map((value) => value === null ? "?" : formatMathNumber(value));
      return `${neighbourLabel(locale, item.step)}: ${observed.join(" · ")}`;
    }
    if (item.kind === splitLayout) {
      return <SplitTask locale={locale} operands={[item.dividend, item.divisor, item.left_part, item.right_part]}
        working={[item.observed_left, item.observed_right, item.observed_total]} />;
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
  function arithmeticFeedback(item: Row) {
    if (item.kind !== undefined || item.blank_position === "result") return null;
    const check = checks.get(item.ordinal);
    return <>
      {item.observed_answer !== null && <span>{t(locale, "review.written")} {item.observed_answer}</span>}
      {check && <span>{check.verdict === "incorrect" ? t(locale, "review.mathIncorrect") : t(locale, "review.mathCorrect")}
        {" "}{t(locale, "review.expected")} {formatMathNumber(check.expected_answer)}</span>}
    </>;
  }
  return <>
    <h2>{heading}</h2>
    {items.length > 0 && <ol className="worksheet-rows">
      {items.map((item, index) => <li key={index}>
        {item.kind === splitLayout ? calculation(item) : <strong>{calculation(item)}</strong>}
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
        </label> : <span>{skipReason(item, draft?.schema_version === "vision-extraction.v3", locale)}</span>}
      </li>)}
    </ol>}
    {document.coverage_allows_confirmation && document.usable.length > 0 &&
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
          <strong className="worksheet-ready" role="status">
            {document.usable.length ? t(locale, "photo.ready") : t(locale, "review.noUsable")}
          </strong>
          <ReviewGaps draft={document.draft} document={document} locale={locale} />
          {document.draft.items.some((item) => item.kind === splitLayout && document.usable.includes(item.ordinal))
            && <p>{t(locale, "review.splitCheck")}</p>}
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
