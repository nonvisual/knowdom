import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useId, useState } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { SplitTask, SplitValues } from "./ParentSplitDivision";
import { usePracticeResult } from "./usePracticeResult";

type Props = {
  documentId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
};

function ResultPanel({ documentId, locale, token, onUnauthorized }: Props) {
  const { data, isFetching, isError, refetch } = usePracticeResult(documentId, token, onUnauthorized);
  const number = new Intl.NumberFormat(locale);

  return (
    <div aria-busy={isFetching}>
      <h2>{t(locale, "practiceResult.title")}</h2>
      {isError ? <p role="alert">{t(locale, "practiceResult.error")}</p> : null}
      {data?.status === "pending" && <p>{t(locale, "practiceResult.pending")}</p>}
      {data?.status === "completed" && (
        <><dl>
          <dt>{t(locale, "practiceResult.correct")}</dt>
          <dd>{t(locale, "practiceResult.correctCount")
            .replace("{correct}", number.format(data.correct_exercise_count))
            .replace("{total}", number.format(12))}</dd>
          <dt>{t(locale, "practiceResult.coins")}</dt>
          <dd>{number.format(data.committed_reward_summary.mission_completion_amount)}</dd>
        </dl>{data.split_division && <section>
          <h3>{t(locale, "practiceResult.splitTitle")}</h3>
          <SplitTask locale={locale} operands={data.split_division.parameters.operands} />
          <p>{data.split_division.outcome === "first" ? t(locale, "parent.first")
            : data.split_division.outcome === "retry" ? t(locale, "parent.retry") : t(locale, "parent.revealed")}</p>
          <p>{t(locale, "parent.attempts")}</p>
          <ol>{data.split_division.answers.map((answer, phase) => <li key={phase}>
            <SplitValues locale={locale} values={answer.split("|")} />
          </li>)}</ol>
          <p>{t(locale, "parent.solution")} <SplitValues locale={locale} values={data.split_division.solution.split("|")} /></p>
        </section>}</>
      )}
      {!data && !isError && <p>{t(locale, "practiceResult.loading")}</p>}
      {(data?.status === "pending" || isError) && (
        <button type="button" className="kd-button worksheet-secondary" disabled={isFetching}
          onClick={() => void refetch()}>{t(locale, "practiceResult.refresh")}</button>
      )}
    </div>
  );
}

export function PracticeResult(props: Props) {
  const [open, setOpen] = useState(false);
  const [client] = useState(() => new QueryClient());
  const panel = useId();

  return (
    <>
      <button type="button" className="kd-button worksheet-secondary" aria-expanded={open}
        aria-controls={panel} onClick={() => setOpen(!open)}>{t(props.locale, "practiceResult.open")}</button>
      <div id={panel} hidden={!open}>
        {open && <QueryClientProvider client={client}><ResultPanel {...props} /></QueryClientProvider>}
      </div>
    </>
  );
}
