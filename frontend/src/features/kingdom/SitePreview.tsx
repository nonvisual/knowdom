import { useId, type RefCallback } from "react";

import type { Pet, ValleySite } from "../../api/valley";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { homes, offersFor, restoration } from "../../shared/valleyPlan";
import { SiteArt } from "./Buildings";
import { Colors } from "./KingdomPanels";
import { LoadIssue, OfferBlock, OfferButton, SaveIssue, SiteLink, type ValleyContext } from "./ValleyActions";
import { FriendShop, HabitatFriend } from "./ValleyFriends";
import { Garden, HabitatTrail, Lab, Ranger } from "./ValleyProjects";
import { Mill, SiteStyles, Workshop } from "./ValleyWorkshop";

function description(locale: Locale, site: ValleySite) {
  const descriptions = {
    garden: t(locale, "valley.detail.garden"), mill: t(locale, "valley.detail.mill"),
    sanctuary: t(locale, "valley.detail.sanctuary"), market: t(locale, "valley.detail.market"),
    lab: t(locale, "valley.detail.lab"), workshop: t(locale, "valley.detail.workshop"),
    ranger_lodge: t(locale, "valley.detail.ranger_lodge"),
    flowers: t(locale, "kingdom.detail.flowers"), banner: t(locale, "kingdom.detail.banner"),
    bridge: t(locale, "kingdom.detail.bridge"), nest: t(locale, "kingdom.detail.nest"),
    pond: t(locale, "kingdom.detail.pond"), treehouse: t(locale, "kingdom.detail.treehouse"),
    tower: t(locale, "kingdom.detail.tower"), castle: t(locale, "kingdom.detail.castle"),
  } satisfies Record<ValleySite, string>;
  return descriptions[site];
}

function Restore({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { locale, valley } = context;
  const offer = restoration(valley, site);
  if (!offer) return null;
  const remaining = valley.balance - offer.price;
  const goal = offersFor(valley, "goal", site)[0];
  return <div className="valley-choice">
    <dl className="town-price">
      <div><dt>{t(locale, "kingdom.price")}</dt>
        <dd>{t(locale, "kingdom.embers", { amount: offer.price })}</dd></div>
      {remaining >= 0 && <div><dt>{t(locale, "kingdom.after")}</dt>
        <dd>{t(locale, "kingdom.embers", { amount: remaining })}</dd></div>}
    </dl>
    {offer.blocked ? <OfferBlock {...context} offer={offer} />
      : <OfferButton {...context} offer={offer} primary showPrice={false}
        label={t(locale, "kingdom.confirm")} testId="kingdom-confirm" />}
    {remaining < 0 && offer.blocked !== "insufficient_embers" && <p>
      {t(locale, "kingdom.shortfall", { amount: -remaining })}
    </p>}
    {valley.goal !== site ? <OfferButton {...context} offer={goal}
      label={t(locale, "kingdom.setGoal")} testId="kingdom-set-goal" />
      : <p className="valley-pill">{t(locale, "kingdom.alreadyGoal")}</p>}
  </div>;
}

function Habitat({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { valley } = context;
  const pet = (Object.keys(homes) as Pet[]).find((key) => homes[key] === site);
  if (!pet) return null;
  return <>
    <HabitatFriend {...context} pet={pet} key={pet} />
    {valley.owned.includes(site) && <HabitatTrail {...context} pet={pet} />}
  </>;
}

function RestoredSite({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { locale, select } = context;
  switch (site) {
    case "garden": return <Garden {...context} />;
    case "lab": return <Lab {...context} />;
    case "ranger_lodge": return <Ranger {...context} />;
    case "workshop": return <Workshop {...context} />;
    case "mill": return <Mill {...context} />;
    case "market": case "sanctuary": return <FriendShop key={site} {...context} shop={site} />;
    case "banner": return <Colors {...context} />;
    case "tower": return <SiteLink locale={locale} select={select} site="castle" />;
    case "nest": return <SiteLink locale={locale} select={select} site="sanctuary" />;
    case "bridge": return <div className="valley-choices">
      <SiteLink locale={locale} select={select} site="treehouse" /><SiteLink locale={locale} select={select} site="mill" />
    </div>;
    default: return null;
  }
}

function focusSite(heading: HTMLHeadingElement | null) {
  heading?.focus({ preventScroll: true });
}

export function SitePreview({ site, saving, saveError, retrySave, retryLoad, close, attach, ...context }: ValleyContext & {
  site: ValleySite; saving: boolean; saveError: boolean; retrySave?: () => void; retryLoad?: () => void;
  close: () => void; attach: RefCallback<HTMLDialogElement>;
}) {
  const { locale, valley } = context;
  const heading = useId();
  const owned = valley.owned.includes(site);
  const style = valley.styles[site];
  const readyCrop = site === "garden" && valley.crop && valley.crop.due_turn <= valley.turn;
  const left = ["mill", "bridge", "tower", "banner", "market", "workshop"].includes(site);
  return <dialog className="town-preview" ref={attach} aria-labelledby={heading} data-testid="kingdom-preview"
    data-left={left} data-site={site} onCancel={(event) => { event.stopPropagation(); event.preventDefault(); close(); }}>
    <header className="valley-preview-header">
      <h2 key={site} ref={focusSite} tabIndex={-1} id={heading}>{kingdomItems(locale)[site]}</h2>
      <button className="valley-preview-close town-small-button" type="button" data-testid="kingdom-cancel"
        onClick={close}>{owned ? t(locale, "kingdom.backToTown") : t(locale, "kingdom.cancel")}</button>
    </header>
    <div className="valley-preview-body" key={site} data-testid="valley-preview-body">
      <div className="town-preview-art">
        <SiteArt item={site} owned level={style?.level} finish={style?.finish} />
        {!owned && <span className="valley-art-caption">{t(locale, "valley.preview")}</span>}
      </div>
      <div className="town-preview-content">
        {owned && <p className="valley-pill" data-testid="valley-restored">{t(locale, "kingdom.restored")}</p>}
        {(!owned || site !== "lab") && <p>{description(locale, site)}</p>}
        {retryLoad && <LoadIssue locale={locale} retry={retryLoad} />}
        <SaveIssue locale={locale} busy={saving} saveError={saveError} retrySave={retrySave} />
        {saving && <p role="status">{t(locale, "kingdom.saving")}</p>}
        {owned && readyCrop && <Garden {...context} />}
        <Habitat {...context} site={site} />
        {owned ? <>
          {!readyCrop && <RestoredSite {...context} site={site} />}
          {site !== "workshop" && <SiteStyles {...context} key={site} site={site} />}
        </> : <Restore {...context} site={site} />}
      </div>
    </div>
  </dialog>;
}
