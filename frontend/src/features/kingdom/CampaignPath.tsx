import { useState } from "react";

import { bookText, campaignLabel } from "../../shared/i18n/campaign";
import { t } from "../../shared/i18n/messages";
import { campaignIds, type CampaignId, type Offer, type Valley } from "../../shared/valleySchema";
import { CampaignArt } from "./CampaignArt";
import { location, routeSteps } from "./CampaignRoutes";
import type { ValleyContext } from "./ValleyActions";

function reached(valley: Valley, id: CampaignId) {
  return valley.owned.some(site => site === id) || id in valley.discoveries ||
    valley.harvested.some(crop => crop === id) || id in valley.beds || !!valley.completed[id] ||
    (id === "garden_light" && valley.garden_light);
}

function DragonPath({ valley, locale }: ValleyContext) {
  const found = valley.encounters.includes("dragon") || !!valley.beds.dragon;
  if (found && !valley.owned.includes("nest")) return <strong>{bookText(locale, "welcomeDragon")}</strong>;
  const done = [valley.owned.includes("nest"), found || (valley.trip?.target === "dragon" && !valley.trip.keepsake),
    found, !!valley.beds.dragon?.name];
  return <ol className="wish-trail dragon-trail" aria-label={bookText(locale, "route")}>
    {(["repairNest", "freeSearch", "collectEgg", "welcomeDragon"] as const).map((key, index) =>
      <li key={key} data-done={done[index]} aria-current={index === done.indexOf(false) ? "step" : undefined}>
        {index === 2 ? <svg viewBox="0 0 48 48" aria-hidden="true">
          <path d="M24 3C10 3 6 25 8 33c4 16 28 16 32 0C42 25 38 3 24 3Z" fill="#91d8b0" stroke="#255646" strokeWidth="2" />
          <path d="m13 26 6-7 6 7 6-7 6 7" fill="none" stroke="#32775c" strokeWidth="4" />
        </svg> : <CampaignArt valley={valley} id={index === 0 ? "nest" : index === 1 ? "ranger_lodge" : "dragon"} />}
        {bookText(locale, key)}
        {done[index] && <small>{bookText(locale, "done")}</small>}
      </li>)}
  </ol>;
}

function nextLandmark(offer?: Offer | null) {
  if (offer?.command.action === "light") return "garden_light";
  if (offer?.command.action === "collect" && offer.site === "ranger_lodge") return "ranger_lodge";
  return campaignIds.find(key => key === offer?.command.target);
}

export function Route({ id, wish, offer, ...context }: ValleyContext & {
  id: CampaignId; wish?: boolean; offer?: Offer | null;
}) {
  const { valley, locale, select } = context;
  const [offset, setOffset] = useState<number>();
  const next = nextLandmark(offer);
  if (id === "dragon" && (!next || next === "nest" || next === "dragon")) return <DragonPath {...context} />;
  const steps = routeSteps(valley, id);
  if (wish || id === "dragon") steps.push(id);
  if (next && !steps.includes(next)) steps.unshift(next);
  if (!steps.length) return null;
  const active = steps.findIndex(step => next ? step === next : !reached(valley, step));
  const last = Math.max(0, steps.length - 3);
  const start = Math.min(last, offset ?? Math.max(0, active - 1));
  return <div className="campaign-route">
    {last > 0 && <div className="campaign-heading">
      <button type="button" className="town-small-button" disabled={!start}
        onClick={() => setOffset(Math.max(0, start - 3))}>{bookText(locale, "previous")}</button>
      <small>{t(locale, "valley.pathRange", { from: start + 1, to: start + 3, total: steps.length })}</small>
      <button type="button" className="town-small-button" disabled={start === last}
        onClick={() => setOffset(Math.min(last, start + 3))}>{bookText(locale, "following")}</button>
    </div>}
    <ol className="wish-trail" aria-label={bookText(locale, "route")} start={start + 1}>
      {steps.slice(start, start + 3).map((step, index) => {
        const site = step === next ? offer?.site : location(valley, step);
        const done = step !== next && reached(valley, step);
        const content = <>
          <CampaignArt valley={valley} id={step} />
          {campaignLabel(locale, step)}
          {done && <small>{bookText(locale, "done")}</small>}
        </>;
        return <li key={step} data-done={done} aria-current={start + index === active ? "step" : undefined}>
          {site ? <button type="button" onClick={() => select(site)}>{content}</button> : content}
        </li>;
      })}
    </ol>
  </div>;
}
