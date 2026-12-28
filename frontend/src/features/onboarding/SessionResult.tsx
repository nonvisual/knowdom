import type { Session } from "../../api/parentHistory";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatMathNumber, formatMissingAddend, formatNeighbourPair, neighbourLabel, neighbourPrompt, signs } from "../../shared/mathNotation";
import { practiceSkillLabel } from "../../shared/practiceSkills";
import { activeMinutes } from "./PracticeCalendar";

type Exercise = Session["exercises"][number];
type Props = { session: Session; locale: Locale };

function exerciseGroup({ parameters }: Exercise) {
  if (parameters.kind === "neighbouring_multiples") return parameters.step;
  return parameters.kind === "compare_natural" ? "comparison" : parameters.operation;
}

function exerciseTask({ parameters }: Exercise, locale: Locale) {
  if (parameters.kind === "neighbouring_multiples") return neighbourPrompt(locale, parameters.target, parameters.step);
  if (parameters.kind === "compare_natural") return formatComparison(parameters.left, parameters.right);
  if (parameters.blank_position !== "result") return formatMissingAddend(parameters.operands, parameters.blank_position);
  return parameters.operands.map(formatMathNumber).join(` ${signs[parameters.operation]} `);
}

function counts(items: Exercise[]) {
  const result = { first: 0, retry: 0, assisted: 0, revealed: 0 };
  for (const { outcome } of items) {
    if (outcome !== "pending") result[outcome]++;
  }
  return result;
}

function missionPurpose({ session, locale }: Props) {
  if (session.lesson_kind === "daily") return t(locale, "missionChoice.main");
  if (session.lesson_kind === "worksheet") return t(locale, "parent.schoolPractice");
  if (session.side_mode === "mixed") return t(locale, "missionChoice.mix");
  if (session.side_mode === "retry") return t(locale, "practice.again");
  if (session.side_skill) return practiceSkillLabel(locale, session.side_skill);
  return t(locale, "missionChoice.side");
}

export function SessionSummary({ session, locale }: Props) {
  const status = {
    completed: t(locale, "parent.complete"), started: t(locale, "parent.started"),
    expired: t(locale, "parent.expired"),
  };
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" });
  const done = session.exercises.filter((e) => e.outcome !== "pending").length;
  const purpose = missionPurpose({ session, locale });
  const purposeAndTime = session.side_minutes === null ? purpose : t(locale, "parent.missionPurposeTime")
    .replace("{purpose}", purpose).replace("{minutes}", String(session.side_minutes));
  return <>
    <div className="parent-row">
      <time dateTime={session.practice_date}>{date.format(new Date(session.practice_date))}</time>
      <span className="parent-status">{status[session.status]}</span>
    </div>
    <div className="parent-meta">
      <div><strong>{purposeAndTime}</strong></div>
      {t(locale, "parent.progress").replace("{done}", String(done))
        .replace("{total}", String(session.exercises.length))}
      {session.coins !== null && t(locale, "parent.coins").replace("{coins}", String(session.coins))}
      <div>{activeMinutes(locale, session.active_ms)}</div>
    </div>
  </>;
}

function Answers({ items, locale }: { items: Exercise[]; locale: Locale }) {
  const outcomes = {
    first: t(locale, "parent.first"), retry: t(locale, "parent.retry"),
    revealed: t(locale, "parent.revealed"), pending: t(locale, "parent.unresolved"),
    assisted: t(locale, "parent.assisted"),
  };
  return <ol className="parent-answers">
    {items.map((exercise, index) => {
      const { parameters, outcome, answers, solution } = exercise;
      const format = parameters.kind === "neighbouring_multiples" ? formatNeighbourPair
        : (answer: string) => answer.replace("R", " R ");
      return (
      <li key={index}>
        <div className="parent-row">
          <strong>{exerciseTask(exercise, locale)}</strong>
          <span>{outcomes[outcome]}</span>
        </div>
        {exercise.assistance && <div>{exercise.assistance === "example"
          ? t(locale, "daily.exampleUsed") : t(locale, "daily.hintUsed")}</div>}
        {answers.length > 0 && <div>{t(locale, "parent.attempts")} {answers.map(format).join(" → ")}</div>}
        {solution !== null && <div>{t(locale, "parent.solution")} <strong>{format(solution)}</strong></div>}
      </li>
      );
    })}
  </ol>;
}

export function SessionResult({ session, locale, hideSummary }: Props & { hideSummary?: boolean }) {
  const operations = {
    addition: t(locale, "parent.addition"), subtraction: t(locale, "parent.subtraction"),
    multiplication: t(locale, "parent.multiplication"), division: t(locale, "parent.division"),
    comparison: t(locale, "parent.comparison"),
  };
  const items = session.exercises;
  const totals = counts(items);
  const help = items.filter((e) => e.outcome !== "first" && (e.answers.length || e.assistance));
  const first = items.filter((e) => e.outcome === "first");
  const labels = {
    assisted: t(locale, "parent.assisted"),
    first: t(locale, "parent.first"), retry: t(locale, "parent.retry"), revealed: t(locale, "parent.revealed"),
  };
  const outcomes = totals.assisted ? ["first", "retry", "assisted", "revealed"] as const
    : ["first", "retry", "revealed"] as const;
  return <>
    {!hideSummary && <SessionSummary session={session} locale={locale} />}
    <dl className="parent-stats">
      {outcomes.map((key) => <div key={key}><dt>{labels[key]}</dt><dd>{totals[key]}</dd></div>)}
    </dl>
    {[...new Set(items.map(exerciseGroup))].map((operation) => {
      const byOperation = counts(items.filter((e) => exerciseGroup(e) === operation));
      const results = outcomes.filter((key) => byOperation[key]);
      return results.length > 0 && <div className="parent-row" key={operation}>
        <strong>{typeof operation === "number" ? neighbourLabel(locale, operation) : operations[operation]}</strong>
        <span>{results.map((key) => `${byOperation[key]} ${labels[key]}`).join(" · ")}</span>
      </div>;
    })}
    {help.length > 0 && <>
      <h3>{t(locale, "parent.help")}</h3>
      <Answers items={help} locale={locale} />
    </>}
    {first.length > 0 && <details>
      <summary>{t(locale, "parent.showFirst").replace("{count}", String(first.length))}</summary>
      <Answers items={first} locale={locale} />
    </details>}
  </>;
}
