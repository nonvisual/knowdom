import { useState } from "react";

import { t } from "../../shared/i18n/messages";
import { dateLabel, PracticeAdvice } from "./PracticeAdvice";
import { ProgressFindings } from "./ProgressSummary";
import { useProgressArchive, type Parent } from "./useParentHistory";

export function ProgressArchive({ parent }: { parent: Parent }) {
  const { locale } = parent;
  const [page, setPage] = useState(0);
  const query = useProgressArchive(parent, page);
  const clock = new Intl.DateTimeFormat(locale, { timeStyle: "medium", timeZone: "Europe/Berlin" });
  return <section className="parent-panel parent-column parent-archive" aria-label={t(locale, "archive.title")}>
    <h2>{t(locale, "archive.title")}</h2>
    {query.isPending && <p role="status">{t(locale, "archive.loading")}</p>}
    {query.isError && <p role="alert">
      <button className="parent-link" onClick={() => void query.refetch()}>{t(locale, "progress.retry")}</button>
    </p>}
    {query.data?.entries.length === 0 && <p>{t(locale, "archive.empty")}</p>}
    {query.data?.entries.map((snapshot, index) => (
      <details className="parent-entry" key={`${snapshot.day}-${snapshot.mission_id}`}>
        <summary>{t(locale, "archive.entry")
          .replace("{date}", dateLabel(snapshot.day, locale))
          .replace("{time}", clock.format(new Date(snapshot.created_at)))
          .replace("{number}", String(index + 1))}
        </summary>
        <PracticeAdvice advice={snapshot.advice} locale={locale} />
        <ProgressFindings items={snapshot.observations} locale={locale} />
      </details>
    ))}
    <div className="parent-row">
      {page > 0 && <button className="parent-link" onClick={() => setPage(page - 1)}>{t(locale, "archive.newer")}</button>}
      {query.data?.has_older && <button className="parent-link" onClick={() => setPage(page + 1)}>
        {t(locale, "archive.older")}
      </button>}
    </div>
  </section>;
}
