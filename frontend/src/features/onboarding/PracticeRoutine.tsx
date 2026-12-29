import { useState } from "react";

import { t, type Locale } from "../../shared/i18n/messages";
import {
  defaultRoutine, practiceLimitSchema, weekdays, type PlanRecommendation, type PracticePlan,
} from "../../shared/practiceRoutine";
import type { Parent } from "./useParentHistory";
import { usePlanPreview, usePracticeRoutine, type PracticePlanSession } from "./usePracticeRoutine";
import "./PracticeRoutine.css";

function minuteLabel(locale: Locale, minutes: number) {
  return t(locale, "routine.minutes").replace("{minutes}", String(minutes));
}

function recommendationCopy(locale: Locale, recommendation: PlanRecommendation) {
  const { reason, minutes, evidence } = recommendation;
  const copy = {
    starting: t(locale, "routine.starting"), current: t(locale, "routine.current"),
    within_limit: t(locale, "routine.withinLimit"), unfinished: t(locale, "routine.shorter"),
  };
  return copy[reason].replace("{minutes}", String(minutes))
    .replace("{count}", String(evidence?.unfinished)).replace("{total}", String(evidence?.considered));
}

type Weekday = typeof weekdays[number];

function chosenDays(days: readonly Weekday[], day: Weekday, checked: boolean) {
  return weekdays.filter((value) => value === day ? checked : days.includes(value));
}

function AvailableDays({ locale, days, name, onChange }: {
  locale: Locale; days: readonly number[]; name: (day: number) => string;
  onChange: (day: Weekday, checked: boolean) => void;
}) {
  return <fieldset className="kd-fieldset routine-days">
    <legend className="kd-field-label">{t(locale, "routine.days")}</legend>
    {weekdays.map((day) => (
      <label key={day} className="kd-choice-card routine-day">
        <input type="checkbox" className="kd-check-control" name="practice-weekdays" value={day}
          checked={days.includes(day)} onChange={(event) => onChange(day, event.currentTarget.checked)} />
        {name(day)}
      </label>
    ))}
  </fieldset>;
}

function PreviewNotice({ locale, stale, onReload, error, retry }: {
  locale: Locale; stale: boolean; onReload?: () => void; error: boolean; retry: () => void;
}) {
  if (!stale && !error) return <p role="status">{t(locale, "routine.loading")}</p>;
  return <div>
    <p className="kd-form-error" role="alert">{stale ? t(locale, "routine.stale") : t(locale, "routine.previewError")}</p>
    <button type="button" className="kd-button" onClick={stale ? onReload : retry}>
      {stale ? t(locale, "routine.reload") : t(locale, "onboarding.retry")}
    </button>
  </div>;
}

type PlanFieldsProps = {
  locale: Locale;
  session: PracticePlanSession;
  buttonLabel: string;
  accepted?: PracticePlan;
  onReload?: () => void;
};

export function PracticePlanFields({ locale, session, buttonLabel, accepted, onReload }: PlanFieldsProps) {
  const initial = accepted?.routine ?? defaultRoutine;
  const [days, setDays] = useState(initial.weekdays);
  const [budget, setBudget] = useState(String(accepted?.limit_minutes ?? defaultRoutine.minutes));
  const [adjusted, setAdjusted] = useState<number>();
  const parsed = practiceLimitSchema.safeParse(Number(budget));
  const { recommendation, query, stale } = usePlanPreview(session, accepted, parsed.data);
  const minutes = recommendation?.choices.find((choice) => choice === adjusted) ?? recommendation?.minutes;
  const evidence = recommendation?.evidence;
  // 1 January 2024 was a Monday. The dates are only for formatting weekday names.
  const dayName = new Intl.DateTimeFormat(locale, { weekday: "long", timeZone: "UTC" });
  const name = (day: number) => dayName.format(new Date(Date.UTC(2024, 0, day)));
  const complete = days.length > 0 && minutes !== undefined;
  return <>
    {accepted && <p>{t(locale, "routine.accepted").replace("{minutes}", String(accepted.routine.minutes))}</p>}
    <AvailableDays locale={locale} days={days} name={name}
      onChange={(day, checked) => setDays((old) => chosenDays(old, day, checked))} />
    <label className="kd-field kd-field-label">
      {t(locale, "routine.limit")}
      <input className="kd-text-input" name="practice-limit" type="number" step={1} required value={budget}
        onChange={(event) => { setBudget(event.currentTarget.value); setAdjusted(undefined); }} />
    </label>
    {!days.length && <p className="kd-form-error" role="alert">{t(locale, "routine.invalid")}</p>}
    {!parsed.success && <p className="kd-form-error" role="alert">{t(locale, "routine.invalidLimit")}</p>}
    {!recommendation && parsed.success && <PreviewNotice locale={locale} stale={stale} onReload={onReload}
      error={query.isError} retry={() => void query.refetch()} />}
    {recommendation && <>
      <p aria-live="polite">{recommendationCopy(locale, recommendation)}</p>
      <label className="kd-field kd-field-label">
        {t(locale, "routine.length")}
        <select className="kd-text-input" name="practice-minutes" value={minutes}
          onChange={(event) => setAdjusted(Number(event.currentTarget.value))}>
          {recommendation.choices.map((choice) => (
            <option key={choice} value={choice}>{minuteLabel(locale, choice)}</option>
          ))}
        </select>
      </label>
    </>}
    {complete && <section aria-label={t(locale, "routine.preview")}>
      <h3>{t(locale, "routine.preview")}</h3>
      <ul className="routine-preview">
        {days.map((day) => <li key={day}>{t(locale, "routine.previewDay")
          .replace("{day}", name(day)).replace("{length}", minuteLabel(locale, minutes))}</li>)}
      </ul>
    </section>}
    {accepted && <input type="hidden" name="plan-version" value={accepted.version} />}
    {evidence && <>
      <input type="hidden" name="plan-evidence-day" value={evidence.latest_unfinished} />
      <input type="hidden" name="plan-unfinished" value={evidence.unfinished} />
      <input type="hidden" name="plan-considered" value={evidence.considered} />
    </>}
    <button className="kd-button onboarding-action" disabled={!complete}>
      {buttonLabel}
    </button>
  </>;
}

export function PracticeRoutineSetting({ parent }: { parent: Parent }) {
  const { locale } = parent;
  const { query, mutation, invalid, stale, reload, submit, edit } = usePracticeRoutine(parent);
  return <section aria-labelledby="practice-routine-title" className="parent-column">
    <h2 id="practice-routine-title">{t(locale, "routine.title")}</h2>
    {query.isPending && <p role="status">{t(locale, "routine.loading")}</p>}
    {query.isError && <div>
      <p role="alert">{t(locale, "routine.loadError")}</p>
      <button className="kd-button" onClick={() => void reload()}>{t(locale, "onboarding.retry")}</button>
    </div>}
    {query.data && <form onSubmit={submit} onChange={edit}>
      {invalid && <p className="kd-form-error" role="alert">{t(locale, "routine.invalid")}</p>}
      {stale && <div>
        <p className="kd-form-error" role="alert">{t(locale, "routine.stale")}</p>
        <button type="button" className="kd-button" onClick={() => void reload()} disabled={query.isFetching}>
          {t(locale, "routine.reload")}
        </button>
      </div>}
      {mutation.isError && !stale && <p className="kd-form-error" role="alert">{t(locale, "routine.saveError")}</p>}
      {mutation.isSuccess && <p role="status">{t(locale, "routine.saved")}</p>}
      <fieldset className="kd-fieldset kd-form-stack" disabled={mutation.isPending || stale || query.isFetching}>
        <PracticePlanFields key={query.dataUpdatedAt} locale={locale} session={parent} accepted={query.data}
          buttonLabel={t(locale, "routine.save")} onReload={() => void reload()} />
      </fieldset>
    </form>}
  </section>;
}
