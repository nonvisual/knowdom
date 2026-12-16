import type { Advice } from "../../api/parentHistory";
import { t, type Locale } from "../../shared/i18n/messages";

export function topicLabels(locale: Locale) {
  return {
    A2: t(locale, "progress.topic.A2"), A3: t(locale, "progress.topic.A3"),
    A4: t(locale, "progress.topic.A4"), A5: t(locale, "progress.topic.A5"),
    A6: t(locale, "progress.topic.A6"),
  };
}

export function dateLabel(iso: string, locale: Locale) {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" }).format(new Date(iso));
}

export function PracticeAdvice({ advice, locale, tomorrow }: {
  advice: Advice | null; locale: Locale; tomorrow?: string;
}) {
  if (!advice) return <p>{t(locale, "advice.legacy")}</p>;
  const { direction, reason, target_date, topics, usual_time } = advice;
  const heading = tomorrow === target_date ? t(locale, "advice.tomorrow") : t(locale, "advice.saved");
  const topicsById = topicLabels(locale);
  const baseline = t(locale, "advice.baseline").replace("{minutes}", String(advice.baseline_minutes));
  const coverage = t(locale, "advice.coverage")
    .replace("{count}", String(advice.measured_days)).replace("{total}", String(advice.observed_days));
  const times = {
    morning: t(locale, "advice.morning"), afternoon: t(locale, "advice.afternoon"),
    evening: t(locale, "advice.evening"),
  };
  const recommendations = {
    more: t(locale, "advice.more"), same: t(locale, "advice.same"), less: t(locale, "advice.less"),
  };
  const reasons = {
    sparse: t(locale, "advice.sparse"), zero: t(locale, "advice.zero"), noTopic: t(locale, "advice.noTopic"),
  };
  const sameReason = advice.baseline_minutes !== null && advice.baseline_minutes < 8
    ? t(locale, "advice.noFocus") : t(locale, "advice.withinRange");
  return <section aria-label={heading}>
    <h3>{t(locale, "advice.dated").replace("{title}", heading).replace("{date}", dateLabel(target_date, locale))}</h3>
    {reason && <p>{reasons[reason]}</p>}
    {direction && <p><strong>{recommendations[direction].replace("{minutes}", String(advice.minutes))}</strong></p>}
    {topics.length > 0 && <ul>
      {topics.map(({ topic_id, minutes }) => <li key={topic_id}>
        {t(locale, "advice.allocation").replace("{topic}", topicsById[topic_id]).replace("{minutes}", String(minutes))}
      </li>)}
    </ul>}
    {usual_time && <p>{t(locale, "advice.usual").replace("{period}", times[usual_time.period])}</p>}
    <details>
      <summary>{t(locale, "advice.evidence")}</summary>
      <p className="parent-meta">{coverage} {advice.baseline_minutes !== null && baseline}</p>
      {direction === "same" && <p className="parent-meta">{sameReason}</p>}
      {direction === "less" && <p className="parent-meta">{t(locale, "advice.cap")}</p>}
      {topics.map(({ topic_id, exercises, help_count, help_sessions }) => (
        <p key={topic_id} className="parent-meta">
          {(topic_id === advice.focus ? t(locale, "advice.focus") : t(locale, "advice.observed"))
            .replace("{topic}", topicsById[topic_id]).replace("{count}", String(help_count))
            .replace("{total}", String(exercises)).replace("{sessions}", String(help_sessions))}
        </p>
      ))}
      {usual_time && <p className="parent-meta">{t(locale, "advice.starts")
        .replace("{count}", String(usual_time.starts)).replace("{total}", String(usual_time.total_starts))
        .replace("{dates}", String(usual_time.dates))}</p>}
    </details>
  </section>;
}
