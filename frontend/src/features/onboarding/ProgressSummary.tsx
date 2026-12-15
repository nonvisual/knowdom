import type { Observation } from "../../api/parentHistory";
import { t, type Locale } from "../../shared/i18n/messages";
import { useProgress, type Parent } from "./useParentHistory";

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
  const topics = {
    A2: t(locale, "progress.topic.A2"), A3: t(locale, "progress.topic.A3"),
    A4: t(locale, "progress.topic.A4"), A5: t(locale, "progress.topic.A5"),
    A6: t(locale, "progress.topic.A6"),
  };
  const topic = item.topic_id && topics[item.topic_id];
  if (item.previous !== null && !topic) return null;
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
    .replace("{topic}", topic ?? "");
  const operations = {
    addition: t(locale, "parent.addition"), subtraction: t(locale, "parent.subtraction"),
    multiplication: t(locale, "parent.multiplication"), division: t(locale, "parent.division"),
  };
  const scope = [item.operation && operations[item.operation], topic].filter(Boolean).join(" · ");
  const heading = scope ? `${scope}: ${label}` : label;
  return <details>
    <summary>{heading}</summary>
    <p className="parent-meta">{detail}</p>
  </details>;
}

export function ProgressSummary({ parent }: { parent: Parent }) {
  const { locale } = parent;
  const query = useProgress(parent);
  const items = query.data?.observations ?? [];
  if (!items.length && !query.data?.updating && !query.isError) return null;
  return <section className="parent-panel parent-insights" aria-label={t(locale, "progress.title")}>
    <h2>{t(locale, "progress.title")}</h2>
    {query.isError ? <button className="parent-link" onClick={() => void query.refetch()}>
      {t(locale, "progress.retry")}
    </button> : query.data?.updating && <p role="status">{t(locale, "progress.updating")}</p>}
    {items.slice(0, 4).map((item, index) => <Finding key={index} item={item} locale={locale} />)}
    {items.length > 4 && <details>
      <summary>{t(locale, "progress.more")}</summary>
      {items.slice(4).map((item, index) => <Finding key={index} item={item} locale={locale} />)}
    </details>}
  </section>;
}
