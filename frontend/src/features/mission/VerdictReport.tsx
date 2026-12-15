import type { FormEvent } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { useVerdictReport, verdictReasons } from "./useVerdictReport";
import "./VerdictReport.css";

export function VerdictReport({ mission, attempt, locale, onUnauthorized }: {
  mission: string;
  attempt: string;
  locale: Locale;
  onUnauthorized: () => void;
}) {
  const report = useVerdictReport(mission, attempt, onUnauthorized);
  const reasonLabels = {
    answer: t(locale, "report.answer"),
    wording: t(locale, "report.wording"),
    rule: t(locale, "report.rule"),
  };
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    report.mutate(new FormData(event.currentTarget).get("reason"));
  }

  if (report.isSuccess) return (
    <p className="report-sent" role="status">
      <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="10" />
        <path d="m7 12 3 3 7-7" />
      </svg>
      {t(locale, "report.sent")}
    </p>
  );
  return (
    <details className="verdict-report">
      <summary>
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 21V4c6-4 9 4 15 0v10c-6 4-9-4-15 0" />
        </svg>
        {t(locale, "report.open")}
      </summary>
      <form className="kd-form-stack" onSubmit={submit}>
        <fieldset className="kd-fieldset kd-form-stack" disabled={report.isPending}>
          <legend>{t(locale, "report.reason")}</legend>
          {verdictReasons.map((reason) => (
            <label key={reason} className="kd-choice-card">
              <input className="kd-check-control" name="reason" type="radio" value={reason} required />
              {reasonLabels[reason]}
            </label>
          ))}
          <button className="kd-button">{t(locale, "report.send")}</button>
        </fieldset>
        {report.isError && <p className="kd-form-error" role="alert">{t(locale, "report.error")}</p>}
      </form>
    </details>
  );
}
