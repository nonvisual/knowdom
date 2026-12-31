import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

import { LanguageSwitch } from "../../shared/i18n/LanguageSwitch";
import { t, type Locale } from "../../shared/i18n/messages";
import { formatComparison, formatMissingAddend, formatNeighbourPair, neighbourPrompt, signs } from "../../shared/mathNotation";
import { SplitTask } from "./ParentSplitDivision";
import { SessionResult, SessionSummary } from "./SessionResult";
import { PracticeCalendar } from "./PracticeCalendar";
import { PracticeResult } from "./PracticeResult";
import { PracticeRoutineSetting } from "./PracticeRoutine";
import { ProgressArchive } from "./ProgressArchive";
import { ProgressSummary } from "./ProgressSummary";
import { TabletSetup } from "./TabletSetup";
import { useConfirmed, useDailyResult, usePreviousPage, useSessions, type Parent } from "./useParentHistory";
import { WorksheetPhoto } from "./WorksheetPhoto";
import "./ParentHome.css";

type Section = "dashboard" | "worksheets" | "history" | "settings";

function PreviousPage({ parent, id }: { parent: Parent; id: string }) {
  const { locale } = parent;
  const query = usePreviousPage(parent, id);
  if (query.isPending) return <p>{t(locale, "parent.loading")}</p>;
  if (query.isError || !query.data.receipt) return <>
    <p role="alert">{t(locale, "review.error")}</p>
    <button className="kd-button" onClick={() => void query.refetch()}>{t(locale, "onboarding.retry")}</button>
  </>;
  const marks = {
    correct: t(locale, "review.mark.correct"), incorrect: t(locale, "review.mark.incorrect"),
    unmarked: t(locale, "review.mark.unmarked"), uncertain: t(locale, "review.mark.uncertain"),
  };
  const items = query.data.receipt.confirmed_items;
  return <><ol>{items.map((item, index) => {
    if ("kind" in item) return <li key={index}>
      <SplitTask locale={locale} operands={item.draft.operands} working={item.answer.split("|")} />
      <div>{marks[item.observed_mark]}</div>
    </li>;
    const text = item.draft?.kind === "neighbouring_multiples"
      ? `${neighbourPrompt(locale, item.draft.target, item.draft.step)}: ${formatNeighbourPair(item.answer)}`
      : item.draft ? formatComparison(item.draft.left, item.draft.right, item.answer)
        : item.blank_position !== "result"
          ? `${formatMissingAddend(item.operands, item.blank_position)} · ${t(locale, "review.written")} ${item.answer}`
        : [item.operands.join(` ${signs[item.operation]} `), item.answer].join(" = ");
    return <li key={index}>{text}<div>{marks[item.observed_mark]}</div></li>;
  })}</ol>
    {items.some((item) => "kind" in item) && <PracticeResult documentId={id} locale={locale}
      token={parent.token} onUnauthorized={parent.onUnauthorized} />}
  </>;
}

function PreviousWorksheets({ parent }: { parent: Parent }) {
  const { locale } = parent;
  const [selected, select] = useState<string>();
  const query = useConfirmed(parent);
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  if (query.isPending) return <p>{t(locale, "parent.loading")}</p>;
  if (query.isError) return <>
    <p role="alert">{t(locale, "review.error")}</p>
    <button className="kd-button" onClick={() => void query.refetch()}>{t(locale, "onboarding.retry")}</button>
  </>;
  if (!query.data.length) return <p>{t(locale, "parent.noPages")}</p>;
  return query.data.map(({ document_id: id, confirmed_at: at }, index) => (
    <div key={id}>
      <button className="parent-link" aria-expanded={selected === id}
        onClick={() => select(selected === id ? undefined : id)}>
        {t(locale, "parent.page").replace("{number}", String(query.data.length - index))
          .replace("{date}", date.format(new Date(at)))}
      </button>
      {selected === id && <PreviousPage parent={parent} id={id} />}
    </div>
  ));
}

function Dashboard({ parent, openHistory }: { parent: Parent; openHistory: () => void }) {
  const { locale } = parent;
  const query = useDailyResult(parent);
  const result = query.data;
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "UTC" });
  return <>
    {query.isError && <p role="alert">{t(locale, "practiceResult.error")}</p>}
    {result && <section className="parent-panel" aria-labelledby="daily-result">
      <h2 id="daily-result">{t(locale, "daily.result")}</h2>
      <time dateTime={result.practice_date}>{date.format(new Date(result.practice_date))}</time>
      <dl className="parent-stats">
        <div><dt>{t(locale, "daily.independent")}</dt><dd>{result.independent}</dd></div>
        <div><dt>{t(locale, "parent.assisted")}</dt><dd>{result.assisted}</dd></div>
        <div><dt>{t(locale, "parent.revealed")}</dt><dd>{result.revealed}</dd></div>
      </dl>
    </section>}
    <Results parent={parent} history={false} empty={result === null ? t(locale, "parent.empty") : null}
      openHistory={openHistory} />
  </>;
}

function Results({ parent, history, openHistory, empty }: {
  parent: Parent; history: boolean; openHistory: () => void; empty: string | null;
}) {
  const { locale } = parent;
  const query = useSessions(parent, !history);
  const [selected, select] = useState<string>();
  if (query.isPending) return <p role="status">{t(locale, "practiceResult.loading")}</p>;
  const latest = query.data?.[0];
  const error = query.isError && <p role="alert">{t(locale, "practiceResult.error")}</p>;
  const refresh = (className: string) => (
    <button className={className} disabled={query.isFetching} onClick={() => void query.refetch()}>
      {query.isError ? t(locale, "onboarding.retry") : t(locale, "practiceResult.refresh")}
    </button>
  );
  if (!query.data || !latest) return <section className="parent-panel">
    {!history && !query.isError && <PracticeCalendar parent={parent} />}
    {query.isError ? error : <p>{empty}</p>}
    {refresh("kd-button")}
  </section>;
  const list = history ? query.data : query.data.slice(1);
  return <div className={history ? "parent-column" : "parent-grid"}>
    {!history && <ProgressSummary parent={parent}
      completed={query.data.find((session) => session.status === "completed")} />}
    {!history && <section className="parent-panel">
      <h2>{t(locale, "parent.latest")}</h2>
      <SessionResult key={latest.mission_id} session={latest} locale={locale} />
      {error}
      {refresh("parent-link")}
    </section>}
    <aside className="parent-panel">
      {history && query.isError && <>{error}{refresh("parent-link")}</>}
      {!history && <PracticeCalendar parent={parent} />}
      {!history && <h2>{t(locale, "parent.recent")}</h2>}
      {!list.length && <p>{t(locale, "parent.noEarlier")}</p>}
      {list.map((session) => {
        const id = session.mission_id;
        const expanded = selected === id;
        return <div key={id} className="parent-entry">
          <button className="parent-link" aria-expanded={expanded}
            onClick={() => select(expanded ? undefined : id)}>
            <SessionSummary session={session} locale={locale} />
          </button>
          {expanded && <SessionResult session={session} locale={locale} hideSummary />}
        </div>;
      })}
      {!history && <button className="parent-link" onClick={openHistory}>
        {t(locale, "parent.all")}
      </button>}
    </aside>
  </div>;
}

export function ParentHome({ name, change, offerSchoolwork, ...parent }: Parent & {
  name: string; change: (locale: Locale) => void; offerSchoolwork: boolean;
}) {
  const { locale } = parent;
  const [client] = useState(() => new QueryClient());
  const [section, navigate] = useState<Section>("dashboard");
  const [previous, showPrevious] = useState(false);
  const [showSchoolwork, setShowSchoolwork] = useState(offerSchoolwork);
  const titles = {
    dashboard: t(locale, "parent.dashboard"), worksheets: t(locale, "parent.worksheets"),
    history: t(locale, "parent.history"), settings: t(locale, "parent.settings"),
  };
  const sections = ["dashboard", "worksheets", "history", "settings"] as const;
  return <QueryClientProvider client={client}>
    <main className="kd-theme parent-home">
      <nav>
        <strong>{t(locale, "onboarding.brand")}</strong>
        {sections.map((key) => <button key={key} className="parent-link"
          aria-current={section === key ? "page" : undefined} onClick={() => navigate(key)}>
          {titles[key]}
        </button>)}
      </nav>
      <div className="parent-body">
        <h1 className="kd-display-heading">{titles[section]}</h1>
        {section === "settings" && <section className="parent-panel parent-column">
          <h2>{t(locale, "parent.profile").replace("{name}", name)}</h2>
          <LanguageSwitch locale={locale} change={change} />
          <PracticeRoutineSetting parent={parent} />
          <TabletSetup {...parent} />
        </section>}
        {section === "worksheets" && <div className="parent-column">
          <section className="parent-panel">
            <WorksheetPhoto {...parent} />
          </section>
          <section className="parent-panel">
            <button className="parent-link" aria-expanded={previous} onClick={() => showPrevious(!previous)}>
              {t(locale, "parent.previous")}
            </button>
            {previous && <PreviousWorksheets parent={parent} />}
          </section>
        </div>}
        {section === "dashboard" && <>
          {showSchoolwork && <section className="parent-panel" aria-labelledby="schoolwork-setup">
            <h2 id="schoolwork-setup">{t(locale, "focus.setup")}</h2>
            <p>{t(locale, "daily.grade")}</p>
            <p>{t(locale, "focus.optional")}</p>
            <div className="worksheet-actions">
              <button type="button" className="kd-button"
                onClick={() => { setShowSchoolwork(false); navigate("worksheets"); }}>
                {t(locale, "focus.share")}
              </button>
              <button type="button" className="kd-button worksheet-secondary"
                onClick={() => { setShowSchoolwork(false); navigate("settings"); }}>
                {t(locale, "focus.chooseDefault")}
              </button>
            </div>
          </section>}
          <Dashboard parent={parent} openHistory={() => navigate("history")} />
        </>}
        {section === "history" && <>
          <ProgressArchive key={`${parent.kidId}-${locale}`} parent={parent} />
          <Results key={section} parent={parent} history empty={t(locale, "parent.noEarlier")}
            openHistory={() => navigate("history")} />
        </>}
      </div>
    </main>
  </QueryClientProvider>;
}
