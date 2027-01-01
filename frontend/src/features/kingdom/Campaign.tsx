import { useState } from "react";

import { bookText, campaignLabel, choiceLabel, type CampaignKey } from "../../shared/i18n/campaign";
import { campaignHint } from "../../shared/i18n/campaignHints";
import { t } from "../../shared/i18n/messages";
import { outcomeLabel, turnLabel } from "../../shared/i18n/valleyLabels";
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

function Wish({ id, ...context }: Page) {
  const { locale, valley, select } = context;
  const step = valley.next_step;
  const site = step?.site ?? location(valley, id);
  const choice = step?.command.action === "welcome" || step?.command.action === "finish" || (step?.command.action === "campaign" &&
    step.command.choice && step.command.choice !== "collect");
  return <section className="campaign-page campaign-wish" data-testid="campaign-wish">
    <CampaignArt id={id} valley={valley} />
    <h3>{bookText(locale, "wish")}{t(locale, "valley.divider")}{campaignLabel(locale, id)}</h3>
    {step?.command.target === id && campaignHint(locale, id) && <p>{campaignHint(locale, id)}</p>}
    <div aria-live="polite" className="valley-choice">
      {step && <strong>{bookText(locale, "next")}{t(locale, "valley.divider")}{stepLabel(locale, step)}</strong>}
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
      <CampaignArt valley={valley} id={id} />
      {hint && <p>{hint}</p>}
      {valley.completed[id] && <span className="valley-pill">{bookText(locale, "unlocked")}</span>}
      <Pin {...context} id={id} />
      <Route {...context} id={id} />
    </div>}
    {site && <SiteLink site={site} select={select} locale={locale} />}
  </>;
}

function Browse(context: ValleyContext) {
  const { locale, valley } = context;
  const [category, chooseCategory] = useState<CampaignKey>("friends");
  const [picked, pick] = useState<CampaignId>();
  const other = offersFor(valley, "wish").map(o => o.command.target)
    .filter(id => id !== "clear" && !groups.some(group => group.ids.includes(id)));
  const categories = other.length ? [...groups, { title: "more" as const, ids: other }] : groups;
  const group = categories.find(item => item.title === category) ?? groups[0];
  const current = picked && group.ids.includes(picked) ? picked : group.ids[0];
  return <div className="campaign-browse">
    <label className="kd-field">{bookText(locale, "browse")}
      <select className="kd-text-input" value={group.title} data-testid="campaign-category"
        onChange={event => chooseCategory(categories.find(item => item.title === event.currentTarget.value)?.title ?? "friends")}>
        {categories.map(({ title }) => <option value={title} key={title}>{bookText(locale, title)}</option>)}
      </select>
    </label>
    <select className="kd-text-input" value={current} aria-label={bookText(locale, group.title)} data-testid="campaign-goal"
      onChange={event => pick(group.ids.find(id => id === event.currentTarget.value))}>
      {group.ids.map(id => <option key={id} value={id}>{campaignLabel(locale, id)}</option>)}
    </select>
    <Discovery key={current} {...context} id={current} />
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
        <label className="kd-field">{bookText(locale, "picture")}
          <select className="kd-text-input" value={page} onChange={event => choose(Number(event.currentTarget.value))}>
            {Array.from({ length: Math.min(8, completed) }, (_, index) => completed - index).map(n =>
              <option key={n} value={n}>{bookText(locale, "picture")}{t(locale, "valley.divider")}{n}</option>)}
          </select>
        </label>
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
    data-testid="campaign-news">{when}{t(locale, "valley.divider")}{label}{t(locale, "valley.go")}</button>;
}
