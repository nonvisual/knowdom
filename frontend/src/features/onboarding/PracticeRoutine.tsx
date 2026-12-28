import { t, type Locale } from "../../shared/i18n/messages";
import { practiceMinutes, weekdays, type PracticeRoutine } from "../../shared/practiceRoutine";
import type { Parent } from "./useParentHistory";
import { usePracticeRoutine } from "./usePracticeRoutine";
import "./PracticeRoutine.css";

export function RoutineFields({ locale, initial }: { locale: Locale; initial: PracticeRoutine }) {
  // 1 January 2024 was a Monday. The dates are only for formatting weekday names.
  const dayName = new Intl.DateTimeFormat(locale, { weekday: "long", timeZone: "UTC" });
  return <>
    <fieldset className="kd-fieldset routine-days">
      <legend className="kd-field-label">{t(locale, "routine.days")}</legend>
      {weekdays.map((day) => (
        <label key={day} className="kd-choice-card routine-day">
          <input type="checkbox" className="kd-check-control" name="practice-weekdays" value={day}
            defaultChecked={initial.weekdays.includes(day)} />
          {dayName.format(new Date(Date.UTC(2024, 0, day)))}
        </label>
      ))}
    </fieldset>
    <label className="kd-field kd-field-label">
      {t(locale, "routine.length")}
      <select className="kd-text-input" name="practice-minutes" defaultValue={initial.minutes}>
        {practiceMinutes.map((minutes) => (
          <option key={minutes} value={minutes}>
            {t(locale, "routine.minutes").replace("{minutes}", String(minutes))}
          </option>
        ))}
      </select>
    </label>
  </>;
}

export function PracticeRoutineSetting({ parent }: { parent: Parent }) {
  const { locale } = parent;
  const { query, mutation, invalid, submit, edit } = usePracticeRoutine(parent);
  return <section aria-labelledby="practice-routine-title" className="parent-column">
    <h2 id="practice-routine-title">{t(locale, "routine.title")}</h2>
    {query.isPending && <p role="status">{t(locale, "routine.loading")}</p>}
    {query.isError && <div>
      <p role="alert">{t(locale, "routine.loadError")}</p>
      <button className="kd-button" onClick={() => void query.refetch()}>{t(locale, "onboarding.retry")}</button>
    </div>}
    {query.data && <form onSubmit={submit} onChange={edit}>
      <fieldset className="kd-fieldset kd-form-stack" disabled={mutation.isPending}>
        <RoutineFields key={JSON.stringify(query.data)} locale={locale} initial={query.data} />
        {invalid && <p className="kd-form-error" role="alert">{t(locale, "routine.invalid")}</p>}
        {mutation.isError && <p className="kd-form-error" role="alert">{t(locale, "routine.saveError")}</p>}
        {mutation.isSuccess && <p role="status">{t(locale, "routine.saved")}</p>}
        <button className="kd-button">{t(locale, "routine.save")}</button>
      </fieldset>
    </form>}
  </section>;
}
