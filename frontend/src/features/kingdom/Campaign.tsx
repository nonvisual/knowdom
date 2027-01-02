import { useRef, useState } from "react";

import { bookText, campaignLabel, choiceLabel, type CampaignKey } from "../../shared/i18n/campaign";
import { campaignHint } from "../../shared/i18n/campaignHints";
import { t } from "../../shared/i18n/messages";
import { outcomeLabel, turnLabel } from "../../shared/i18n/valleyLabels";
import { focusScreen } from "../../shared/ui/focusScreen";
import { offersFor } from "../../shared/valleyPlan";
import type { CampaignId, Offer, Valley } from "../../shared/valleySchema";
import { actionTitle, Available, Blocked, Hang, isPlacement, Pin, Project, type Page } from "./CampaignActions";
import { CampaignArt } from "./CampaignArt";
import { isFestival, groups, location, Route, scenes } from "./CampaignRoutes";
import { OfferButton, SiteLink, type ValleyContext } from "./ValleyActions";
import "./campaign.css";

export { CampaignPlace } from "./CampaignPlace";

function stepLabel(locale: ValleyContext["locale"], offer: Offer) {
  const { command } = offer;
  if (command.action === "campaign" && command.choice && command.choice !== "collect") {
    return campaignLabel(locale, command.target);
  }
  if (command.action === "finish") return bookText(locale, "useSite");
  return actionTitle(locale, offer);
}

const trails = {
  otter: ["pond", "boat", "otter"],
  hare: ["treehouse", "glider", "hare"],
  bat: ["hollow_oak", "echo_post", "bat"],
} as const;

function FriendTrail({ id, valley, locale }: Page) {
  if (id !== "otter" && id !== "hare" && id !== "bat") return null;
  return <ol className="wish-trail">{trails[id].map(step => {
    const done = step === "otter" || step === "hare" || step === "bat" ? valley.beds[step]
      : step === "boat" || step === "glider" ? valley.completed[step] : valley.owned.includes(step);
    const art = step === "pond" || step === "treehouse" ? `${step}-after` : step;
    return <li key={step} data-done={!!done}>
      <img alt="" src={new URL(`./art/${art}.webp`, import.meta.url).href} />
      {done && <span>{bookText(locale, "unlocked")}</span>}
      {campaignLabel(locale, step)}
    </li>;
  })}</ol>;
}

function needsChoice(step: Offer | null | undefined) {
  const command = step?.command;
  return command?.action === "welcome" || command?.action === "finish" ||
    (command?.action === "campaign" && command.choice && command.choice !== "collect");
}

function Wish({ id, ...context }: Page) {
  const { locale, valley, select } = context;
  const step = valley.next_step;
  const site = step?.site ?? location(valley, id);
  const choice = needsChoice(step);
  return <section className="campaign-page campaign-wish" data-testid="campaign-wish">
    <CampaignArt id={id} valley={valley} />
    <h3>{bookText(locale, "wish")}{t(locale, "valley.divider")}{campaignLabel(locale, id)}</h3>
    <FriendTrail id={id} {...context} />
    {step?.command.target === id && campaignHint(locale, id) && <p>{campaignHint(locale, id)}</p>}
    <div aria-live="polite" className="valley-choice">
      {step && (choice || step.blocked) && <strong>{bookText(locale, "next")}{t(locale, "valley.divider")}{stepLabel(locale, step)}</strong>}
      {step && !choice && (step.blocked && step.blocked !== "insufficient_embers"
        ? <Blocked {...context} offer={step} /> : <Available {...context} offer={step} />)}
      {site && <SiteLink site={site} select={select} locale={locale} />}
    </div>
    <Route id={id} {...context} />
    <OfferButton {...context} offer={offersFor(valley, "wish", "clear")[0]} label={campaignLabel(locale, "clear")} />
  </section>;
}

function Discovery({ id, ...context }: Page) {
  const { locale, valley, select } = context;
  const site = location(valley, id);
  const hint = campaignHint(locale, id);
  const direct = (isFestival(id) || scenes.includes(id)) && valley.wish !== id;
  return <>
    {direct ? <Project {...context} id={id} /> : <div className="campaign-page">
      <h3>{campaignLabel(locale, id)}</h3>
      <CampaignArt valley={valley} id={id} />
      {hint && <p>{hint}</p>}
      {valley.completed[id] && <span className="valley-pill">{bookText(locale, "unlocked")}</span>}
      <Pin {...context} id={id} />
      <Route {...context} id={id} />
    </div>}
    {site && <SiteLink site={site} select={select} locale={locale} />}
  </>;
}

const covers: Partial<Record<CampaignKey, CampaignId>> = {
  friends: "fox", journeys: "island", stories: "star_chart", growing: "pumpkin", studies: "soil",
  plans: "glider", festivals: "theatre", scenes: "diorama", places: "castle",
};

function Browse(context: ValleyContext) {
  const { locale, valley } = context;
  const [page, navigate] = useState<{ category?: CampaignKey; goal?: CampaignId }>({});
  const header = useRef<HTMLDivElement>(null);
  const other = offersFor(valley, "wish").map(o => o.command.target)
    .filter(id => id !== "clear" && !groups.some(group => group.ids.includes(id)));
  const categories = other.length ? [...groups, { title: "more" as const, ids: other }] : groups;
  const group = categories.find(item => item.title === page.category);
  const current = group?.ids.find(id => id === page.goal);
  function open(category?: CampaignKey, goal?: CampaignId) {
    navigate({ category, goal });
    focusScreen(header.current);
    header.current?.scrollIntoView({ block: "nearest" });
  }
  return <div className="campaign-browse">
    <div className="campaign-heading" ref={header} tabIndex={-1}>
      {group && <button className="town-small-button" type="button" onClick={() => open(current ? group.title : undefined)}>
        {t(locale, "kingdom.cancel")}
      </button>}
      <h3>{bookText(locale, group?.title ?? "browse")}</h3>
    </div>
    {current ? <Discovery key={current} {...context} id={current} /> :
      <div className="campaign-tiles">
        {group ? group.ids.map(id =>
          <button key={id} type="button" className="town-small-button" data-testid={`campaign-goal-${id}`}
            onClick={() => open(group.title, id)}>
            <CampaignArt id={id} valley={valley} />
            {campaignLabel(locale, id)}
          </button>) : categories.map(({ title, ids }) =>
          <button key={title} type="button" className="town-small-button" data-testid={`campaign-category-${title}`}
            onClick={() => open(title)}>
            <CampaignArt id={covers[title] ?? ids[0]} valley={valley} />
            {bookText(locale, title)}
          </button>)}
      </div>}
    <small>{bookText(locale, "safe")}</small>
  </div>;
}

function pictureCaption({ locale, valley }: ValleyContext) {
  const number = Math.max(1, Math.ceil(valley.turn / 3));
  const detail = valley.turn ? (valley.turn - 1) % 3 + 1 : 0;
  return `${bookText(locale, "picture")} ${number} · ${bookText(locale, "detail")} ${detail}/3`;
}

function Chronicle(context: ValleyContext) {
  const { valley, locale } = context;
  const completed = Math.floor(valley.turn / 3);
  const [selected, choose] = useState<number>();
  const page = selected ?? completed;
  const picture = valley.pictures?.[page];
  return <details className="valley-style">
    <summary>{campaignLabel(locale, "picture")}{t(locale, "valley.divider")}{pictureCaption(context)}</summary>
    <div className="valley-choice">
      {(valley.turn % 3 !== 0 || !completed) && <CampaignArt id="picture" valley={valley} />}
      {completed > 0 && <>
        <div className="campaign-tiles">
          {Array.from({ length: Math.min(8, completed) }, (_, index) => completed - index).map(n =>
            <button type="button" className="town-small-button" key={n} aria-pressed={page === n} onClick={() => choose(n)}>
              <CampaignArt id="picture" valley={valley} turn={n * 3} />
              {bookText(locale, "picture")}{t(locale, "valley.divider")}{n}
            </button>)}
        </div>
        <CampaignArt id="picture" valley={valley} turn={page * 3} />
        {picture?.color && <span className="valley-pill">{choiceLabel(locale, "picture", picture.color)}</span>}
        {page === completed ? <PictureActions {...context} /> :
          picture?.site && <SiteLink site={picture.site} locale={locale} select={context.select} />}
      </>}
    </div>
  </details>;
}

function PictureActions(context: ValleyContext) {
  const { valley, locale } = context;
  const colours = offersFor(valley, "campaign", "picture").filter(o => !isPlacement(o));
  return <>
    {colours.length > 0 && <fieldset className="kd-fieldset">
      <legend>{bookText(locale, "recolour")}</legend>
      <div className="valley-choices">{colours.map(o => <Available key={o.command.choice} {...context} offer={o} />)}</div>
    </fieldset>}
    <Hang {...context} id="picture" />
  </>;
}

export function CampaignBook(context: ValleyContext) {
  const { valley, locale } = context;
  return <div className="campaign campaign-book" data-testid="campaign-book">
    {valley.wish ? <>
      <Wish {...context} id={valley.wish} />
      <details className="valley-style"><summary>{bookText(locale, "more")}</summary><Browse {...context} /></details>
    </> : <Browse {...context} />}
    <Chronicle {...context} />
  </div>;
}

function spotlight(valley: Valley) {
  const ready = valley.forecast.filter(row => row.due_turn <= valley.turn);
  return ready.find(row => row.target === valley.next_step?.command.target || row.target === valley.wish)
    ?? ready.find(row => row.kind === "encounter") ?? ready.find(row => row.kind !== "harvest") ?? ready[0];
}

export function CampaignNews(context: ValleyContext) {
  const { valley, locale, select } = context;
  const latest = spotlight(valley);
  const next = valley.next_step;
  const due = [...valley.forecast].sort((a, b) => a.due_turn - b.due_turn)[0];
  const site = latest?.site ?? next?.site ?? due?.site;
  if (!site) return null;
  const label = latest ? outcomeLabel(locale, latest) : next ? stepLabel(locale, next) : outcomeLabel(locale, due);
  const when = latest ? bookText(locale, "ready") : next ? bookText(locale, "next") : turnLabel(locale, due.due_turn - valley.turn);
  return <button type="button" className="campaign-news town-small-button" onClick={() => select(site)}
    data-testid="campaign-news">{when}{t(locale, "valley.divider")}{t(locale, "valley.openSite", { where: label })}</button>;
}
