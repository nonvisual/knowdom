import { useId, type FormEvent, type ReactNode, type RefCallback } from "react";

import type { SplitParameters, SplitRetry, SplitRow } from "../../api/splitDivision";
import { t, type Locale } from "../../shared/i18n/messages";
import { signs } from "../../shared/mathNotation";
import { focusScreen } from "../../shared/ui/focusScreen";
import { canEditSplit, splitNumberPattern, splitRows, type SplitWorking } from "./splitWorking";

function rowName(locale: Locale, row: SplitRow) {
  if (row === "left") return t(locale, "split.left");
  return row === "right" ? t(locale, "split.right") : t(locale, "split.total");
}

function partQuestions({ operands: [, divisor, left, right] }: SplitParameters) {
  return { left: `${left} ${signs.division} ${divisor}`, right: `${right} ${signs.division} ${divisor}` };
}

export function SplitQuestion({ task, locale }: { task: SplitParameters; locale: Locale }) {
  const [dividend, divisor, left, right] = task.operands;
  const question = `${dividend} ${signs.division} ${divisor} = □`;
  const split = `${dividend} = ${left} + ${right}`;
  return <div className="numeric-exercise split-card">
    <div className="numeric-calculation">{question}</div>
    <div>
      <p>{t(locale, "split.use")}</p>
      <p className="split-equation">{split}</p>
    </div>
    <p>{t(locale, "split.method").replace("{divisor}", String(divisor))}</p>
  </div>;
}

export function SplitSolution({ task, answer: { left, right, total } }: {
  task: SplitParameters; answer: SplitWorking["values"];
}) {
  const [dividend, divisor] = task.operands;
  const questions = partQuestions(task);
  const solved = `${dividend} ${signs.division} ${divisor} = ${total}`;
  const equalities = [`${questions.left} = ${left}`, `${questions.right} = ${right}`, `${left} + ${right} = ${total}`];
  return <div className="numeric-exercise split-card">
    <p className="numeric-calculation">{solved}</p>
    <ul className="split-solution">
      {equalities.map((text) => <li key={text}>{text}</li>)}
    </ul>
  </div>;
}

export function SplitControls({ task, working, retry, locale, attach, change, edit, confirm, submit, children }: {
  task: SplitParameters; working: SplitWorking; retry: SplitRetry | null | undefined; locale: Locale;
  attach: RefCallback<HTMLElement>;
  change: (value: string) => void; edit: (row: SplitRow) => void; confirm: () => void; submit: () => void;
  children: ReactNode;
}) {
  const hintId = useId();
  const { row, values, confirmed } = working;
  const step = splitRows.indexOf(row);
  const back = step > 0 ? splitRows[step - 1] : undefined;
  const questions = { ...partQuestions(task), total: `${values.left} + ${values.right}` };
  const hint = retry ? `${rowName(locale, retry.wrong)}:` : "";
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (row === "total") submit();
    else confirm();
  }
  return <form className="kd-form-stack" ref={attach} onSubmit={onSubmit}>
    <div className="practice-count">
      <span aria-live="polite">{t(locale, "split.step").replace("{step}", String(step + 1))}</span>
      <progress max={3} value={step + 1} aria-label={t(locale, "split.progress")} />
    </div>
    {retry && <p id={hintId}>
      <strong>{hint}</strong>{" "}
      {retry.wrong === "total" ? t(locale, "split.hintTotal") : t(locale, "split.hintPart")}{" "}
      {t(locale, "split.checkAll")}
    </p>}
    {splitRows.map((field) => {
      if (!canEditSplit(working, field)) return null;
      const label = rowName(locale, field);
      if (field === row) {
        const fieldLabel = `${label}: ${questions[field]} =`;
        return <label key={field} className="kd-field kd-field-label">
          {fieldLabel}
          <input ref={focusScreen} className="kd-text-input" name={field} autoComplete="off"
            inputMode="decimal" enterKeyHint={field === "total" ? "done" : "next"}
            aria-describedby={retry?.wrong === field ? hintId : undefined}
            required maxLength={32} pattern={splitNumberPattern} value={values[field]}
            onChange={(event) => change(event.currentTarget.value)} />
        </label>;
      }
      if (!(field === "total" ? values.total : confirmed[field])) return null;
      const summary = `${label}: ${questions[field]} · ${t(locale, "split.entry").replace("{value}", values[field])}`;
      return <div className="split-working" key={field}>
        <p>{summary}</p>
        <button type="button" className="kd-button runner-secondary"
          aria-label={t(locale, "split.editRow").replace("{row}", label)} onClick={() => edit(field)}>
          {t(locale, "split.edit")}
        </button>
      </div>;
    })}
    <button className="kd-button runner-primary" type="submit">
      {row === "total" ? t(locale, "split.submit") : t(locale, "split.confirm")}
    </button>
    <div className="runner-actions">
      {back && <button className="kd-button runner-secondary" type="button" onClick={() => edit(back)}>
        {t(locale, "split.back")}
      </button>}
      {children}
    </div>
  </form>;
}
