import { useState } from "react";

import { bookText, campaignLabel, choiceLabel } from "../../shared/i18n/campaign";
import { campaignHint } from "../../shared/i18n/campaignHints";
import { t, type Locale } from "../../shared/i18n/messages";
import { offerLabel, turnLabel } from "../../shared/i18n/valleyLabels";
import { offersFor } from "../../shared/valleyPlan";
import type { CampaignId, Offer, Valley } from "../../shared/valleySchema";
import { SiteArt } from "./Buildings";
import { CampaignArt } from "./CampaignArt";
import { Route } from "./CampaignPath";
import { isFestival, journeys, places, scenes, showFestivals, souvenirs } from "./CampaignRoutes";
import { OfferBlock, OfferButton, SiteLink, type ValleyContext } from "./ValleyActions";

export type Page = ValleyContext & { id: CampaignId };

export function Pin({ id, ...context }: Page) {
  const { locale, valley } = context;
  if (valley.wish === id) return <strong className="valley-pill">{bookText(locale, "wish")}</strong>;
  const wish = offersFor(valley, "wish", id)[0];
  return <OfferButton {...context} offer={wish} label={bookText(locale, "pin")} />;
}

export function actionTitle(locale: Locale, offer: Offer) {
  const cmd = offer.command;
  if (cmd.action === "shape") return choiceLabel(locale, cmd.target, cmd.choice);
  if (cmd.action === "upgrade" && cmd.choice === "third") return bookText(locale, "third");
  if (cmd.action !== "campaign") return offerLabel(locale, offer);
  const id = cmd.target;
  if (cmd.choice) return choiceLabel(locale, id, cmd.choice);
  const label = campaignLabel(locale, id);
  if (journeys.includes(id)) return `${bookText(locale, "start")}: ${label}`;
  if (isFestival(id)) return `${bookText(locale, "newPlan")}: ${label}`;
  if (id === "keeper" || id === "carver") return `${bookText(locale, "activate")}: ${label}`;
  return label;
}

export function Available({ offer, ...context }: ValleyContext & { offer: Offer }) {
  return <div className="campaign-action">
    <OfferButton {...context} offer={offer} label={actionTitle(context.locale, offer)} />
  </div>;
}

export function Blocked({ offer, ...context }: ValleyContext & { offer: Offer }) {
  const { locale, valley, select } = context;
  const busy = offer.blocked === "project_busy";
  const project = [valley.expedition, valley.construction, valley.study, valley.trip, valley.crop,
    ...Object.values(valley.plots)].find(row => row?.target === offer.command.target);
  const left = project ? project.due_turn - valley.turn : 0;
  return <div className="valley-choice">
    <OfferBlock {...context} offer={offer} />
    {busy && <p>{bookText(locale, "busy")}</p>}
    {offer.blocked === "project_not_ready" &&
      <p>{left > 0 ? turnLabel(locale, left) : bookText(locale, "choose")}</p>}
    {offer.blocked === "supplies_missing" && <SiteLink site="garden" select={select} locale={locale} />}
  </div>;
}

type PlanOffer = Offer & { command: Extract<Offer["command"], { action: "campaign" }> };

function Placement({ offers, id, saved, ...context }: Page & { offers: PlanOffer[]; saved?: CampaignId | null }) {
  const { locale, valley } = context;
  const [picked, pick] = useState<string>();
  const selected = offers.find(o => o.command.choice === (picked ?? saved ?? valley.designs[id])) ?? offers[0];
  const hanging = id === "picture" || isFestival(id);
  const label = offers.every(isPlacement) ? bookText(locale, "place") : campaignLabel(locale, id);
  return <div className="valley-choice">
    <details className="campaign-placement">
      <summary>{label}{(!hanging || saved) && <>{t(locale, "valley.divider")}
        {saved ? campaignLabel(locale, saved) : actionTitle(locale, selected)}</>}</summary>
      <div className="campaign-tiles">{offers.map(o => {
        const site = places.find(place => place === o.command.choice);
        return <button type="button" className="town-small-button" key={o.command.choice}
          aria-pressed={selected === o} data-testid={`campaign-placement-${id}-${o.command.choice}`}
          onClick={() => pick(o.command.choice)}>
          {site && <SiteArt item={site} valley={valley} owned />}
          {actionTitle(locale, o)}
        </button>;
      })}</div>
      {hanging && <Available {...context} offer={selected} />}
    </details>
    {!hanging && <Available {...context} offer={selected} />}
  </div>;
}

export function isPlacement(offer: PlanOffer) {
  return places.some(place => place === offer.command.choice);
}

export function Hang({ id, ...context }: Page) {
  const { valley } = context;
  const offers = offersFor(valley, "campaign", id).filter(isPlacement);
  if (!offers.length) return null;
  const saved = isFestival(id) ? valley.souvenirs?.[id] : valley.pictures?.[Math.floor(valley.turn / 3)]?.site;
  return <Placement {...context} id={id} offers={offers} saved={saved} />;
}

export function Options({ id, offers, ...context }: Page & { offers: PlanOffer[] }) {
  const { valley, locale } = context;
  const available = offers.filter(o => !o.blocked || o.blocked === "insufficient_embers")
    .sort((a, b) => Number(b.command.choice === "collect") - Number(a.command.choice === "collect"));
  const blocked = offers.find(o => o.blocked && o.blocked !== "already_owned");
  const current = valley.construction?.target === id ? valley.staging : valley.designs[id];
  if (!available.length) return blocked ? <>
    {blocked.price > 0 && <small>{t(locale, "kingdom.embers", { amount: blocked.price })}</small>}
    <Blocked {...context} offer={blocked} />
  </> : null;
  if (available.length > 3) return <Placement {...context} id={id} offers={available} />;
  return <div className="valley-choices campaign-options">{available.map(o => <div key={o.command.choice}
    className="campaign-option" data-collect={o.command.choice === "collect"} data-current={current === o.command.choice}>
    <Available {...context} offer={o} />
    {current === o.command.choice && <small>{bookText(locale, "saved")}</small>}
  </div>)}</div>;
}

function Progress({ id, valley, locale }: Page) {
  const project = [valley.expedition, valley.construction].find(row => row?.target === id);
  if (!project) return null;
  const left = project.due_turn - valley.turn;
  return <strong role="status">{left > 0 ? turnLabel(locale, left) :
    valley.construction === project && !valley.staging ? bookText(locale, "choose") : bookText(locale, "ready")}</strong>;
}

export function FestivalNote({ id, locale }: Page) {
  if (!isFestival(id)) return null;
  return <p className="campaign-reward">{bookText(locale, "celebrate")} <strong>{bookText(locale, souvenirs[id])}</strong></p>;
}

export function Project({ id, ...context }: Page) {
  const { valley, locale } = context;
  const offers = offersFor(valley, "campaign", id).filter(o => !isFestival(id) || !isPlacement(o));
  const active = valley.construction?.target === id;
  const saved = active ? valley.staging : valley.designs[id];
  const hint = campaignHint(locale, id, showFestivals(valley));
  const completed = valley.completed[id];
  const souvenir = isFestival(id) && souvenirs[id];
  const [preview, show] = useState<"first" | "second">();
  return <article className="campaign-page" data-project={id} data-active={active}>
    <CampaignArt valley={valley} id={id} preview={completed ? undefined : preview} />
    <div className="campaign-heading">
      <strong>{campaignLabel(locale, id)}</strong>
      <Progress {...context} id={id} />
      {completed && <span className="valley-pill">{bookText(locale, "unlocked")}</span>}
    </div>
    <FestivalNote {...context} id={id} />
    {!active && hint && <p>{hint}</p>}
    {!active && saved && <p>{bookText(locale, "saved")}{t(locale, "valley.divider")}{choiceLabel(locale, id, saved)}</p>}
    {scenes.includes(id) && !completed && <div className="valley-choices">
      {offers[0]?.blocked === "item_locked" && <p>{bookText(locale, "useSite")}</p>}
      {(["first", "second"] as const).map(choice => <button key={choice} type="button" className="town-small-button"
        aria-pressed={(preview ?? "first") === choice} onClick={() => show(choice)}>
        {bookText(locale, "preview")}{t(locale, "valley.divider")}{choiceLabel(locale, id, choice)}
      </button>)}
      <small>{bookText(locale, "freeChanges")}</small>
    </div>}
    <Options {...context} id={id} offers={offers} />
    {souvenir && <Hang {...context} id={id} />}
    <Pin {...context} id={id} />
    <Route {...context} id={id} />
  </article>;
}

export function priority(valley: Valley, ids: CampaignId[]) {
  const wanted = valley.next_step?.command.target;
  const underway = [valley.construction, valley.expedition].find(row => row && ids.includes(row.target));
  return underway?.target ?? ids.find(id => id === wanted) ?? ids.find(id =>
    valley.offers.some(o => o.command.target === id && o.command.action !== "wish" && !o.blocked)) ?? ids[0];
}
