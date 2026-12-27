import { useState } from "react";

import type { PracticeTopic } from "../../api/practiceFocus";
import type { Worksheet } from "../../api/worksheetReview";
import { t, type Locale } from "../../shared/i18n/messages";
import { needsNewWorksheet, type PracticeFocus } from "./usePracticeFocus";

function topicLabel(locale: Locale, topic: PracticeTopic) {
  return topic === "multiplication" ? t(locale, "parent.multiplication") : t(locale, "parent.division");
}

export function PracticeFocusSetting({ locale, focus, worksheetBusy }: {
  locale: Locale; focus: PracticeFocus; worksheetBusy: boolean;
}) {
  const { query, mutation } = focus;
  const topics = query.data?.topics;
  return <section aria-labelledby="practice-focus-title">
    <h2 id="practice-focus-title">{t(locale, "focus.title")}</h2>
    <p>{t(locale, "daily.grade")}</p>
    {topics && <p aria-live="polite">{topics.length
      ? t(locale, "focus.current").replace("{topics}", new Intl.ListFormat(locale)
        .format(topics.map((topic) => topicLabel(locale, topic))))
      : t(locale, "focus.default")}</p>}
    {query.isError && !query.data && <p role="alert">{t(locale, "focus.readError")}</p>}
    {mutation.isError && mutation.variables === null && <p role="alert">{t(locale, "focus.saveError")}</p>}
    <div className="worksheet-actions">
      <button type="button" className="kd-button worksheet-secondary"
        disabled={worksheetBusy || mutation.isPending} onClick={() => mutation.mutate(null)}>
        {t(locale, "focus.chooseDefault")}
      </button>
      {query.isError && !query.data && <button type="button" className="parent-link"
        onClick={() => void query.refetch()}>{t(locale, "onboarding.retry")}</button>}
    </div>
  </section>;
}

export function WorksheetTopics({ document, locale, focus, busy, onReview }: {
  document: Worksheet; locale: Locale; focus: PracticeFocus; busy: boolean;
  onReview: () => void;
}) {
  const [selected, select] = useState(document.topics);
  const { mutation } = focus;
  const stale = mutation.variables != null && needsNewWorksheet(mutation.error);
  const failed = mutation.variables != null && mutation.isError;
  const available = selected.filter((topic) => document.topics.includes(topic));

  function save() {
    const [first, ...rest] = available;
    if (!first || document.draft_revision === null) return;
    mutation.mutate({ document_id: document.document_id, draft_revision: document.draft_revision,
      topics: [first, ...rest] });
  }

  return <>
    {document.topics.length ? <fieldset className="kd-fieldset kd-form-stack" disabled={busy || stale}>
      <legend className="kd-field-label">{t(locale, "focus.detected")}</legend>
      <p>{t(locale, "focus.topicsOnly")}</p>
      {document.topics.map((topic) => <label key={topic} className="kd-choice-card">
        <input type="checkbox" className="kd-check-control" checked={available.includes(topic)}
          onChange={() => select((topics) => topics.includes(topic)
            ? topics.filter((picked) => picked !== topic) : [...topics, topic])} />
        {topicLabel(locale, topic)}
      </label>)}
      <div className="worksheet-actions">
        <button type="button" className="kd-button" disabled={!available.length} onClick={save}>
          {t(locale, "focus.useTopics")}
        </button>
      </div>
    </fieldset> : <p>{t(locale, "focus.noTopics")}</p>}
    {failed && <p role="alert">{stale ? t(locale, "focus.stale") : t(locale, "focus.saveError")}</p>}
    <div className="worksheet-actions">
      <button type="button" className="kd-button worksheet-secondary" disabled={busy} onClick={onReview}>
        {t(locale, "focus.reviewAnswers")}
      </button>
    </div>
  </>;
}
