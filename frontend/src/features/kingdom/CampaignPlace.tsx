import { useState } from "react";

import { bookText, campaignLabel, type CampaignKey } from "../../shared/i18n/campaign";
import { campaignHint, upgradeHint } from "../../shared/i18n/campaignHints";
import { t } from "../../shared/i18n/messages";
import { turnLabel } from "../../shared/i18n/valleyLabels";
import { offersFor } from "../../shared/valleyPlan";
import type { CampaignId, Discovery, ValleySite } from "../../shared/valleySchema";
import { SiteArt } from "./Buildings";
import { Available, Blocked, Pin, priority, Project } from "./CampaignActions";
import { CampaignArt, CampaignObject } from "./CampaignArt";
import { festivals, journeys, plans, Route, scenes, souvenirs, stories, studies } from "./CampaignRoutes";
import { Basket, type ValleyContext } from "./ValleyActions";

type Place = ValleyContext & { site: ValleySite };

function Bed({ bed, ...context }: ValleyContext & { bed: "" | "second" | "third" | "moss" }) {
  const { locale, valley } = context;
  const growing = bed ? valley.plots[bed] : valley.crop;
  const harvest = offersFor(valley, "harvest").find(o => o.command.choice === bed);
  const plant = offersFor(valley, "plant").filter(o => o.command.choice === bed && !o.blocked &&
    (bed || !["berries", "luminous"].includes(o.command.target)));
  if (!bed && growing && ["berries", "luminous"].includes(growing.target)) return null;
  if (!plant.length && !growing) return null;
  const labels = { second: "bed_two", third: "bed_three", moss: "moss_bed" } as const;
  const title = bed ? campaignLabel(locale, labels[bed]) : bookText(locale, "firstBed");
  return <section className="valley-station" data-station="garden" data-bed={bed}>
    <strong>{title}</strong>
    {growing && <div className="valley-station-hero">
      <CampaignObject id={growing.due_turn > valley.turn ? "sprout" : growing.target} />
      <p>{campaignLabel(locale, growing.target)}{t(locale, "valley.divider")}
        {growing.due_turn > valley.turn ? turnLabel(locale, growing.due_turn - valley.turn) : bookText(locale, "ready")}</p>
    </div>}
    {harvest && !harvest.blocked && <Available {...context} offer={harvest} />}
    {plant.length > 0 && <details open={plant.length <= 3 || plant.some(o => o.command.target === valley.wish)}>
      <summary>{bookText(locale, "growing")}</summary>
      <div className="valley-choices">{plant.map(o => <Available key={o.command.target} {...context} offer={o} />)}</div>
    </details>}
  </section>;
}

function Harvest({ site, ...context }: Place) {
  const { valley } = context;
  const showBasket = site === "moss_bed" || (valley.crop && !["berries", "luminous"].includes(valley.crop.target));
  const actions = offersFor(valley, "campaign").filter(o => ["pick_all", "replant"].includes(o.command.target));
  return <>
    {showBasket && <Basket {...context} />}
    {actions.length > 0 && <div className="valley-choices">{actions.map(o => <Available key={o.command.target} {...context} offer={o} />)}</div>}
  </>;
}

const thirdStudy: Partial<Record<ValleySite, Discovery>> = {
  garden: "soil", flowers: "pigments", banner: "weaving", nest: "warmth", pond: "waterproofing",
  bridge: "lenses", treehouse: "wind", mill: "warmth", ranger_lodge: "wind", lab: "lenses",
  workshop: "weaving", market: "pigments", sanctuary: "warmth", tower: "lenses",
};

function Shapes({ site, ...context }: Place) {
  const { locale, valley } = context;
  const shapes = offersFor(valley, "shape", site);
  const third = offersFor(valley, "upgrade", site).find(o => o.command.choice === "third" && o.blocked !== "already_owned");
  if (!shapes.length && !third) return null;
  const study = thirdStudy[site];
  return <details className="valley-style" open={valley.next_step?.command.action === "upgrade" && valley.next_step.command.choice === "third"}>
    <summary>{bookText(locale, "designs")}</summary>
    <div className="valley-choice">
      <div className="campaign-shapes">{shapes.map(o => <div data-shape={o.command.choice} key={o.command.choice}>
        <SiteArt item={site} owned level={valley.styles[site]?.level} finish={valley.styles[site]?.finish} shape={o.command.choice} />
        <Available offer={o} {...context} />
        {valley.designs[site] === o.command.choice && <small>{bookText(locale, "saved")}</small>}
      </div>)}</div>
      {third && <div className="valley-choice">
        <span className="campaign-upgrade"><SiteArt item={site} owned level={3}
          shape={valley.designs[site]} finish={valley.styles[site]?.finish} /></span>
        {third.blocked && third.blocked !== "insufficient_embers" ? <>
          <strong>{bookText(locale, "third")}</strong>
          <p>{upgradeHint(locale, site) ?? (study && campaignLabel(locale, study))}</p>
          {study && <Pin {...context} id={study} />}
        </> : <Available {...context} offer={third} />}
      </div>}
    </div>
  </details>;
}

function Research({ id, ...context }: ValleyContext & { id: CampaignId }) {
  const { locale, valley } = context;
  const offer = offersFor(valley, "research", id)[0];
  if (!offer) return null;
  return <div className="valley-choice">
    <p>{campaignHint(locale, id)}</p>
    {offer.blocked === "already_owned" ? <span className="valley-pill">{bookText(locale, "unlocked")}</span> : <>
      {offer.blocked && offer.blocked !== "insufficient_embers" ? <Blocked {...context} offer={offer} />
        : <Available {...context} offer={offer} />}
      <Pin {...context} id={id} />
      <Route {...context} id={id} />
    </>}
  </div>;
}

function Section({ ids, category, ...context }: ValleyContext & { ids: CampaignId[]; category: CampaignKey }) {
  const { locale, valley } = context;
  const [picked, pick] = useState<CampaignId>();
  const outcome = ids.find(id => id === context.outcome?.target);
  const study = ids.find(id => id === valley.study?.target);
  const current = picked && ids.includes(picked) ? picked : outcome ?? study ?? priority(valley, ids);
  if (!current) return null;
  const active = [outcome, study, valley.next_step?.command.target, valley.construction?.target, valley.expedition?.target].includes(current);
  return <details className="valley-style" open={active || (category === "journeys" && ids.length === 1 && !!valley.completed[current])}>
    <summary>{bookText(locale, category)}{t(locale, "valley.divider")}{campaignLabel(locale, current)}</summary>
    <div className="valley-choice">
      {ids.length > 1 && <select className="kd-text-input" aria-label={bookText(locale, category)} value={current}
        onChange={event => pick(ids.find(id => id === event.currentTarget.value))}>
        {ids.map(id => <option key={id} value={id}>{campaignLabel(locale, id)}</option>)}
      </select>}
      {category === "studies" ? <Research {...context} id={current} /> : <Project key={current} {...context} id={current} />}
    </div>
  </details>;
}

const sections: [CampaignKey, CampaignId[]][] = [
  ["journeys", journeys], ["plans", plans], ["stories", stories], ["food", ["roll", "double_treat", "shared_picnic", "bouquet"]],
  ["festivals", festivals], ["scenes", scenes],
];

export function CampaignPlace({ site, ...context }: Place) {
  const { valley } = context;
  const owned = valley.owned.includes(site);
  const local = offersFor(valley, "campaign").filter(o => o.site === site);
  const ids = [...new Set(local.map(o => o.command.target))].filter(id =>
    id !== site && !["picture", "replant", "pick_all"].includes(id));
  const extras = ids.filter(id => !sections.some(([, members]) => members.includes(id)));
  return <div className="campaign campaign-place">
    {(!owned || site === "crossing") && <Project {...context} id={site} />}
    {site === "garden" && <>
      <Harvest {...context} site={site} />
      <Bed {...context} bed="" /><Bed {...context} bed="second" /><Bed {...context} bed="third" />
    </>}
    {site === "moss_bed" && owned && <><Harvest {...context} site={site} /><Bed {...context} bed="moss" /></>}
    {site === "lab" && <LabStudies {...context} />}
    {sections.map(([title, members]) => <Section key={title} {...context} category={title}
      ids={members.filter(id => ids.includes(id))} />)}
    <Section {...context} category="extras" ids={extras} />
    {owned && <Shapes site={site} {...context} />}
    {owned && <Gallery {...context} site={site} />}
  </div>;
}

function Gallery({ valley, site, locale }: Place) {
  const pages = Object.entries(valley.pictures ?? {}).filter(([, picture]) => picture.site === site).reverse();
  const gifts = festivals.filter(id => valley.souvenirs?.[id] === site);
  const [picked, pick] = useState<string>();
  const page = pages.find(([index]) => index === picked)?.[0] ?? pages[0]?.[0];
  if (!page && !gifts.length) return null;
  return <details className="valley-style">
    <summary>{campaignLabel(locale, "gallery")}</summary>
    <div className="valley-choice">
      {page && <>
        <select className="kd-text-input" aria-label={bookText(locale, "picture")} value={page}
          onChange={event => pick(event.currentTarget.value)}>
          {pages.map(([index]) => <option value={index} key={index}>
            {bookText(locale, "picture")}{t(locale, "valley.divider")}{index}
          </option>)}
        </select>
        <CampaignArt id="picture" valley={valley} turn={Number(page) * 3} />
      </>}
      {gifts.map(id => <figure key={id}>
        <CampaignArt id={id} valley={valley} />
        <figcaption>{bookText(locale, souvenirs[id])}</figcaption>
      </figure>)}
    </div>
  </details>;
}

function LabStudies(context: ValleyContext) {
  const { locale, valley } = context;
  const study = valley.study;
  return <>
    {study && studies.slice(2).includes(study.target) && <p role="status">{campaignLabel(locale, study.target)}
      {t(locale, "valley.divider")}{turnLabel(locale, study.due_turn - valley.turn)}</p>}
    <Section {...context} category="studies" ids={studies.slice(2)} />
  </>;
}
