import { useRef, useState } from "react";

import { bookText, campaignLabel, choiceLabel, type CampaignKey } from "../../shared/i18n/campaign";
import { campaignHint } from "../../shared/i18n/campaignHints";
import { t } from "../../shared/i18n/messages";
import { outcomeLabel, turnLabel } from "../../shared/i18n/valleyLabels";
import { focusScreen } from "../../shared/ui/focusScreen";
import { offersFor } from "../../shared/valleyPlan";
import type { CampaignId, Offer, Valley } from "../../shared/valleySchema";
import { actionTitle, Available, Blocked, FestivalNote, Hang, isPlacement, Pin, Project, type Page } from "./CampaignActions";
import { CampaignArt } from "./CampaignArt";
import { Route } from "./CampaignPath";
import { Sites } from "./KingdomPanels";
import { isFestival, groups, location, scenes, showFestivals, visibleGoal } from "./CampaignRoutes";
import { OfferButton, petLabel, SiteLink, type ValleyContext } from "./ValleyActions";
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

function needsChoice(step: Offer | null | undefined) {
  const command = step?.command;
  return command?.action === "welcome" || command?.action === "finish" ||
    (command?.action === "campaign" && command.choice && command.choice !== "collect");
}

function RangerWait({ locale, offer }: { locale: ValleyContext["locale"]; offer?: Offer | null }) {
  if (offer?.blocked !== "project_not_ready" || offer.site === "nest") return null;
  return <p>{t(locale, "valley.tripBusy")}</p>;
}

function Wish({ id, ...context }: Page) {
  const { locale, valley, select } = context;
  const step = valley.next_step;
  const site = step?.site ?? location(valley, id);
  const choice = needsChoice(step);
  const hint = campaignHint(locale, id, showFestivals(valley));
  return <section className="campaign-page campaign-wish" data-testid="campaign-wish">
    <h3>{bookText(locale, "wish")}{t(locale, "valley.divider")}{campaignLabel(locale, id)}</h3>
    <Route key={`${id}-${step?.command.target}`} id={id} wish offer={step} {...context} />
    {id === "dragon" && <RangerWait locale={locale} offer={step} />}
    <FestivalNote id={id} {...context} />
    {id !== "dragon" && step?.command.target === id && hint && <p>{hint}</p>}
    <div aria-live="polite" className="valley-choice">
      {step && (choice || step.blocked) && <strong>{bookText(locale, "next")}{t(locale, "valley.divider")}{stepLabel(locale, step)}</strong>}
      {step && !choice && (step.blocked && step.blocked !== "insufficient_embers"
        ? <Blocked {...context} offer={step} /> : <Available {...context} offer={step} />)}
      {site && <SiteLink site={site} select={select} locale={locale} />}
    </div>
    <OfferButton {...context} offer={offersFor(valley, "wish", "clear")[0]} label={campaignLabel(locale, "clear")} />
  </section>;
}

function dragonOffer(valley: Valley) {
  if (!valley.owned.includes("nest")) return offersFor(valley, "restore", "nest")[0];
  if (valley.trip) return offersFor(valley, "collect", valley.trip.target)[0];
  if (valley.expedition) return offersFor(valley, "campaign", valley.expedition.target)
    .find(offer => offer.command.choice === "collect");
  return offersFor(valley, "search", "dragon")[0];
}

function DragonDiscovery(context: ValleyContext) {
  const { locale, valley, select } = context;
  const offer = dragonOffer(valley);
  return <div className="campaign-page">
    <h3>{campaignLabel(locale, "dragon")}</h3>
    <Route {...context} id="dragon" offer={offer} />
    <RangerWait locale={locale} offer={offer} />
    {!valley.owned.includes("nest") && <p>{campaignHint(locale, "dragon")}</p>}
    {valley.wish !== "dragon" && offer && (offer.blocked === "project_not_ready"
      ? <Blocked {...context} offer={offer} /> : <Available {...context} offer={offer} />)}
    <Pin {...context} id="dragon" />
    <SiteLink site={offer?.site ?? "nest"} select={select} locale={locale} />
  </div>;
}

function Discovery({ id, ...context }: Page) {
  const { locale, valley, select } = context;
  if (id === "dragon" && (valley.encounters.includes("dragon") || valley.beds.dragon)) {
    const named = valley.beds.dragon?.name;
    return <div className="campaign-page">
      <h3>{petLabel(locale, valley, id)}</h3>
      {valley.encounters.includes("dragon") && <p>{t(locale, "valley.egg")}</p>}
      <SiteLink site="nest" select={select} locale={locale}>{named ? undefined : bookText(locale, "welcomeDragon")}</SiteLink>
    </div>;
  }
  if (id === "dragon") return <DragonDiscovery {...context} />;
  const site = location(valley, id);
  const hint = campaignHint(locale, id, showFestivals(valley));
  const direct = (isFestival(id) || scenes.includes(id)) && valley.wish !== id;
  return <>
    {direct ? <Project {...context} id={id} /> : <div className="campaign-page">
      <h3>{campaignLabel(locale, id)}</h3>
      <CampaignArt valley={valley} id={id} />
      <Route {...context} id={id} />
      {hint && <p>{hint}</p>}
      {valley.completed[id] && <span className="valley-pill">{bookText(locale, "unlocked")}</span>}
      <Pin {...context} id={id} />
    </div>}
    {site && <SiteLink site={site} select={select} locale={locale} />}
  </>;
}

const covers: Partial<Record<CampaignKey, CampaignId>> = {
  friends: "fox", journeys: "island", stories: "star_chart", growing: "pumpkin", studies: "soil",
  plans: "glider", scenes: "diorama", places: "castle",
};

function firstBook(valley: Valley) {
  return !valley.harvested.length && !valley.completed.survey && !showFestivals(valley);
}

function Browse(context: ValleyContext) {
  const { locale, valley } = context;
  const [page, navigate] = useState<{ category?: CampaignKey; goal?: CampaignId }>({});
  const [expanded, expand] = useState(false);
  const [planning, plan] = useState(false);
  const header = useRef<HTMLDivElement>(null);
  const other = offersFor(valley, "wish").map(o => o.command.target)
    .filter(id => id !== "clear" && !groups.some(group => group.ids.includes(id)));
  const categories = groups.map(group => ({ ...group, ids: group.ids.filter(id => visibleGoal(valley, id)) }))
    .filter(group => group.ids.length);
  if (other.length) categories.push({ title: "more", ids: other });
  const firstVisit = !expanded && firstBook(valley);
  const visible = firstVisit ? categories.filter(({ title }) =>
    ["friends", "places", "studies", "growing"].includes(title)) : categories;
  const group = categories.find(item => item.title === page.category);
  const current = group?.ids.find(id => id === page.goal);
  function open(category?: CampaignKey, goal?: CampaignId) {
    if (!category) plan(false);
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
    {group?.title === "places" && !current && <div className="valley-choices">
      <button type="button" className="town-small-button" aria-pressed={!planning}
        onClick={() => plan(false)}>{t(locale, "kingdom.seeSite")}</button>
      <button type="button" className="town-small-button" aria-pressed={planning}
        data-testid="campaign-plan-place" onClick={() => plan(true)}>{bookText(locale, "planPlace")}</button>
    </div>}
    {group?.title === "places" && !planning ? <Sites {...context} /> :
      current ? <Discovery key={current} {...context} id={current} /> :
      <div className="campaign-tiles" data-opening={firstVisit && !group}>
        {group ? group.ids.map(id =>
          <button key={id} type="button" className="town-small-button" data-testid={`campaign-goal-${id}`}
            onClick={() => open(group.title, id)}>
            <CampaignArt id={id} valley={valley} />
            {campaignLabel(locale, id)}
          </button>) : visible.map(({ title, ids }) =>
          <button key={title} type="button" className="town-small-button" data-testid={`campaign-category-${title}`}
            onClick={() => open(title)}>
            <CampaignArt id={covers[title] ?? ids[0]} valley={valley} />
            {bookText(locale, title)}
          </button>)}
      </div>}
    {!group && firstVisit && <button className="town-small-button" type="button" onClick={() => expand(true)}>
      {bookText(locale, "more")}
    </button>}
    {current && <small>{bookText(locale, "safe")}</small>}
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
    {valley.turn > 0 && <Chronicle {...context} />}
  </div>;
}

function spotlight(valley: Valley) {
  const ready = valley.forecast.filter(row => row.due_turn <= valley.turn);
  return ready.find(row => row.target === valley.next_step?.command.target || row.target === valley.wish)
    ?? ready.find(row => row.kind === "encounter") ?? ready.find(row => row.kind !== "harvest") ?? ready[0];
}

export function CampaignNews(context: ValleyContext) {
  const { valley, locale, select } = context;
  const next = valley.next_step;
  const latest = next?.command.action === "welcome" ? undefined : spotlight(valley);
  const due = [...valley.forecast].sort((a, b) => a.due_turn - b.due_turn)[0];
  const site = latest?.site ?? next?.site ?? due?.site;
  if (!site) return null;
  const label = latest ? outcomeLabel(locale, latest) : next ? stepLabel(locale, next) : outcomeLabel(locale, due);
  const when = latest ? bookText(locale, "ready") : next ? bookText(locale, "next") : turnLabel(locale, due.due_turn - valley.turn);
  return <button type="button" className="campaign-news town-small-button" onClick={() => select(site)}
    data-testid="campaign-news">{when}{t(locale, "valley.divider")}{t(locale, "valley.openSite", { where: label })}</button>;
}
