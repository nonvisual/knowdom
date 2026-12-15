import type { FormEvent } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { useVerdictReport, verdictReasons } from "./useVerdictReport";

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
  const errorMessage = report.atLimit ? t(locale, "report.limit") : t(locale, "report.error");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    report.mutate(new FormData(event.currentTarget).get("reason"));
  }

  if (report.isSuccess) return <p role="status">{t(locale, "report.sent")}</p>;
  return (
    <details>
      <summary>{t(locale, "report.open")}</summary>
      <form className="kd-form-stack" onSubmit={submit}>
        <fieldset className="kd-form-stack" disabled={report.isPending || report.atLimit}>
          <legend>{t(locale, "report.reason")}</legend>
          {verdictReasons.map((reason) => (
            <label key={reason}><input name="reason" type="radio" value={reason} required />
              {" "}{reasonLabels[reason]}
            </label>
          ))}
          <button className="kd-button">{t(locale, "report.send")}</button>
        </fieldset>
        {report.isError && <p role="alert">{errorMessage}</p>}
      </form>
    </details>
  );
}
