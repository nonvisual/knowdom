import { useState } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import { type Parent, useCalendar } from "./useParentHistory";

export function activeMinutes(locale: Locale, ms: number | null) {
  if (ms === null) return t(locale, "parent.unknownTime");
  const minutes = ms > 0 && ms < 60_000 ? "< 1" : String(Math.round(ms / 60_000));
  return t(locale, "parent.active").replace("{minutes}", minutes);
}

export function PracticeCalendar({ parent }: { parent: Parent }) {
  const { locale } = parent;
  const [selected, select] = useState<string>();
  const query = useCalendar(parent);
  if (query.isPending) return <p>{t(locale, "parent.loading")}</p>;
  if (query.isError) return <>
    <p role="alert">{t(locale, "practiceResult.error")}</p>
    <button className="parent-link" onClick={() => void query.refetch()}>{t(locale, "onboarding.retry")}</button>
  </>;
  const days = query.data;
  const current = days.find((d) => d.day === selected) ?? days[days.length - 1];
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" });
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "narrow", timeZone: "UTC" });
  const offset = (new Date(days[0].day).getUTCDay() + 6) % 7;
  const label = (day: string, count: number) =>
    [date.format(new Date(day)), t(locale, "parent.sessions").replace("{count}", String(count))].join(", ");
  const details = [t(locale, "parent.sessions").replace("{count}", String(current.sessions))];
  if (current.sessions) details.push(activeMinutes(locale, current.active_ms));
  return <section aria-label={t(locale, "parent.calendar")} className="practice-calendar">
    <h2>{t(locale, "parent.calendar")}</h2>
    <div className="practice-days">
      {days.slice(0, 7).map((d, i) => <span key={d.day} aria-hidden="true">
        {weekday.format(Date.UTC(2024, 0, 1 + i))}
      </span>)}
      {days.map(({ day, sessions }, i) => <button key={day}
        style={i === 0 ? { gridColumnStart: offset + 1 } : undefined}
        aria-label={label(day, sessions)}
        aria-pressed={current.day === day} className={sessions ? "practiced" : undefined}
        onClick={() => select(day)}>{Number(day.slice(-2))}</button>)}
    </div>
    <p aria-live="polite">
      <strong>{date.format(new Date(current.day))}</strong><br />
      {details.join(" · ")}
    </p>
  </section>;
}
