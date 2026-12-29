import type { Observation, Session } from "../../api/parentHistory";
import { t, type Locale } from "../../shared/i18n/messages";
import { PracticeAdvice, topicLabels } from "./PracticeAdvice";
import { useProgress, type Parent } from "./useParentHistory";

function bandLabel(band: NonNullable<Observation["band"]>, locale: Locale) {
  const { layout, operand_digits, feature, quotient_digits } = band;
  const digits = t(locale, "progress.band.digits").replace("{digits}", operand_digits.join(", "));
  const quotient = quotient_digits === null ? "" :
    t(locale, "progress.band.quotient").replace("{count}", String(quotient_digits));
  const arrangement = layout === "column" ? t(locale, "progress.band.column") : t(locale, "progress.band.inline");
  const steps = {
    carry: t(locale, "progress.band.carry"), noCarry: t(locale, "progress.band.noCarry"),
    borrow: t(locale, "progress.band.borrow"), noBorrow: t(locale, "progress.band.noBorrow"),
    regroup: t(locale, "progress.band.regroup"), noRegroup: t(locale, "progress.band.noRegroup"),
    remainder: t(locale, "progress.band.remainder"), noRemainder: t(locale, "progress.band.noRemainder"),
  };
  let step = steps[feature];
  if (layout === "inline") {
    if (feature === "carry" || feature === "borrow") step = t(locale, "progress.band.crossesPlace");
    if (feature === "noCarry" || feature === "noBorrow") step = t(locale, "progress.band.samePlace");
  }
  return [arrangement, digits, step, quotient].filter(Boolean).join(" · ");
}

function Finding({ item, locale }: { item: Observation; locale: Locale }) {
  const label = {
    solved: t(locale, "progress.solved"), finished: t(locale, "progress.finished"),
    first: t(locale, "progress.first"), help: t(locale, "progress.help"),
    offOne: t(locale, "progress.offOne"), offTen: t(locale, "progress.offTen"),
    remainder: t(locale, "progress.remainder"), improved: t(locale, "progress.improved"),
    declined: t(locale, "progress.declined"), endingUp: t(locale, "progress.endingUp"),
    endingDown: t(locale, "progress.endingDown"), days: t(locale, "progress.days"),
    morning: t(locale, "progress.morning"), afternoon: t(locale, "progress.afternoon"),
    evening: t(locale, "progress.evening"), seconds: t(locale, "progress.seconds"),
  }[item.kind].replace("{count}", String(item.count));
  const topic = item.topic_id && topicLabels(locale)[item.topic_id];
  if (item.previous !== null && (!topic || !item.band)) return null;
  const band = item.band && bandLabel(item.band, locale);
  const evidence = item.previous !== null ? t(locale, "progress.comparison") :
    item.kind === "days" ? t(locale, "progress.streak") :
    item.kind === "seconds" ? t(locale, "progress.measured") :
    ["morning", "afternoon", "evening"].includes(item.kind) ? t(locale, "progress.starts") :
    ["offOne", "offTen", "remainder"].includes(item.kind) ? t(locale, "progress.matches") :
    t(locale, "progress.sample");
  const detail = evidence
    .replace("{count}", String(item.count)).replace("{total}", String(item.total))
    .replace("{sessions}", String(item.sessions)).replace("{old}", String(item.previous))
    .replace("{before}", String(item.previous_total)).replace("{earlier}", String(item.previous_sessions))
    .replace("{topic}", [topic, band].filter(Boolean).join(" · "));
  const operations = {
    addition: t(locale, "parent.addition"), subtraction: t(locale, "parent.subtraction"),
    multiplication: t(locale, "parent.multiplication"), division: t(locale, "parent.division"),
  };
  const scope = [item.operation && operations[item.operation], topic, band].filter(Boolean).join(" · ");
  const heading = scope ? `${scope}: ${label}` : label;
  return <details>
    <summary>{heading}</summary>
    <p className="parent-meta">{detail}</p>
  </details>;
}

export function ProgressFindings({ items, locale }: { items: Observation[]; locale: Locale }) {
  return <>
    {items.slice(0, 4).map((item, index) => <Finding key={index} item={item} locale={locale} />)}
    {items.length > 4 && <details>
      <summary>{t(locale, "progress.more")}</summary>
      {items.slice(4).map((item, index) => <Finding key={index} item={item} locale={locale} />)}
    </details>}
  </>;
}

export function ProgressSummary({ parent, completed }: { parent: Parent; completed?: Session }) {
  const { locale } = parent;
  const query = useProgress(parent, completed);
  const snapshot = query.data;
  const items = query.data?.observations ?? [];
  if (!snapshot?.through_mission_id && !query.updating && !query.isError) return null;
  return <section className="parent-panel parent-insights" aria-label={t(locale, "progress.title")}>
    <h2>{t(locale, "progress.title")}</h2>
    {query.updating && <p role="status">{t(locale, "progress.updating")}</p>}
    {query.isError && <button className="parent-link" onClick={() => void query.refetch()}>
      {t(locale, "progress.retry")}
    </button>}
    {snapshot?.through_mission_id && <PracticeAdvice advice={snapshot.advice} locale={locale}
      tomorrow={snapshot.tomorrow} />}
    <ProgressFindings items={items} locale={locale} />
  </section>;
}
