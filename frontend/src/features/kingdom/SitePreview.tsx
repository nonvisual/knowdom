import { useId } from "react";

import type { Forecast, Pet, ValleySite } from "../../api/valley";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { campaignLabel } from "../../shared/i18n/campaign";
import { t, type Locale } from "../../shared/i18n/messages";
import { forestSites, homes, offersFor, restoration, visiblePets, waitingAt } from "../../shared/valleyPlan";
import { PetArt } from "./PetArt";
import { SiteArt } from "./Buildings";
import { SiteDecorations } from "./SiteDecorations";
import { CampaignPlace } from "./Campaign";
import { Colors } from "./KingdomPanels";
import { LoadIssue, OfferBlock, OfferButton, petLabel, SaveIssue, SiteLink, type ValleyContext } from "./ValleyActions";
import { FriendShop, HabitatFriend } from "./ValleyFriends";
import { Garden, HabitatTrail, Lab, Ranger } from "./ValleyProjects";
import { Mill, SiteStyles, Workshop } from "./ValleyWorkshop";

function description(locale: Locale, site: ValleySite) {
  const descriptions: Partial<Record<ValleySite, string>> = {
    garden: t(locale, "valley.detail.garden"), mill: t(locale, "valley.detail.mill"),
    sanctuary: t(locale, "valley.detail.sanctuary"), market: t(locale, "valley.detail.market"),
    lab: t(locale, "valley.detail.lab"), workshop: t(locale, "valley.detail.workshop"),
    ranger_lodge: t(locale, "valley.detail.ranger_lodge"),
    flowers: t(locale, "kingdom.detail.flowers"), banner: t(locale, "kingdom.detail.banner"),
    bridge: t(locale, "kingdom.detail.bridge"), nest: t(locale, "kingdom.detail.nest"),
    pond: t(locale, "kingdom.detail.pond"), treehouse: t(locale, "kingdom.detail.treehouse"),
    tower: t(locale, "kingdom.detail.tower"), castle: t(locale, "kingdom.detail.castle"),
  };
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
  const { valley, locale, visit } = context;
  const pets = visiblePets(valley).filter((pet) => homes[pet] === site);
  return pets.map((pet) => {
    if (pets.length > 1 && valley.beds[pet] && !offersFor(valley, "welcome", pet).length) {
      return <button key={pet} className="town-small-button" type="button" onClick={() => visit?.(pet)}>
        {t(locale, "valley.petOpen", { what: petLabel(locale, valley, pet) })}
      </button>;
    }
    return <div key={pet} className="valley-choice">
      <HabitatFriend {...context} pet={pet} />
      {valley.owned.includes(site) && <HabitatTrail {...context} pet={pet} />}
    </div>;
  });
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
    case "nest": return context.valley.beds.dragon ? <SiteLink locale={locale} select={select} site="sanctuary" /> : null;
    case "bridge": return <div className="valley-choices">
      <SiteLink locale={locale} select={select} site="treehouse" /><SiteLink locale={locale} select={select} site="mill" />
    </div>;
    default: return null;
  }
}

function focusSite(heading: HTMLHeadingElement | null) {
  heading?.focus({ preventScroll: true });
}

function Unrestored({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { locale, valley } = context;
  const hasDragon = valley.encounters.includes("dragon") || valley.beds.dragon;
  const caption = site === "nest" && hasDragon ? null : description(locale, site);
  const planter = site === "garden" && (valley.crop || offersFor(valley, "plant", "berries").some((o) => !o.blocked));
  return <>
    <div className="town-preview-art" data-forest={forestSites.includes(site)}>
      <SiteArt item={site} valley={valley} />
    </div>
    {caption && <p>{caption}</p>}
    {planter && valley.crop && <Garden {...context} />}
    {forestSites.includes(site) ? <CampaignPlace {...context} site={site} /> : <Restore {...context} site={site} />}
    {planter && !valley.crop && <Garden {...context} />}
  </>;
}

function OakFriends({ valley, visit, locale }: ValleyContext) {
  const friends = visiblePets(valley).filter(pet => valley.beds[pet]?.hangout === "hollow_oak");
  const balcony = (valley.styles.hollow_oak?.level ?? 1) >= 2;
  const residents = (["keeper", "carver"] as const).filter(id =>
    valley.completed[id] && (balcony || valley.designs.keeper === id));
  return <>
    {!!residents.length && <div className="oak-residents">
      {residents.map(id => <figure key={id} data-resident={id}>
        <img alt="" src={new URL(`./art/${id}.webp`, import.meta.url).href} />
        <figcaption>{campaignLabel(locale, id)}</figcaption>
      </figure>)}
    </div>}
    {!!friends.length && <div className="oak-friends">
    {friends.map(pet => <button key={pet} type="button" onClick={() => visit?.(pet)}>
      <PetArt pet={pet} growth={valley.beds[pet]?.growth ?? 0} />
      <strong>{petLabel(locale, valley, pet)}</strong>
    </button>)}
    </div>}
  </>;
}

function searchingAt({ trip }: ValleyContext["valley"], site: ValleySite) {
  return trip !== null && !trip.keepsake && homes[trip.target] === site;
}

function Place({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { locale, valley, outcome } = context;
  if (site === "nest" && !valley.owned.includes(site) && (valley.encounters.includes("dragon") || valley.beds.dragon)) {
    return <>
      <HabitatFriend {...context} pet="dragon" />
      <details className="valley-style">
        <summary>{kingdomItems(locale)[site]}</summary>
        <Unrestored site={site} {...context} />
      </details>
    </>;
  }
  if (!valley.owned.includes(site)) return <Unrestored site={site} {...context} />;
  const campaign = <CampaignPlace {...context} site={site} />;
  const first = outcome && isCampaignOutcome(outcome);
  const habitat = <Habitat {...context} site={site} />;
  const meeting = outcome?.kind === "encounter" || searchingAt(valley, site);
  if (waitingAt(valley, site) || (site === "nest" && !valley.beds.dragon)) return <>
    <div className="valley-welcome-first">{habitat}</div>
    <RestoredSite {...context} site={site} />
    <details className="valley-style">
      <summary>{kingdomItems(locale)[site]}</summary>
      {campaign}
      <SiteStyles {...context} site={site} />
    </details>
  </>;
  return <>
    {site === "castle" && <div className="town-preview-art">
      <SiteArt item={site} valley={valley} />
    </div>}
    {site === "hollow_oak" && <OakFriends {...context} />}
    <p className="valley-pill" data-testid="valley-restored">{t(locale, "kingdom.restored")}</p>
    {first && campaign}
    {meeting && habitat}
    <RestoredSite {...context} site={site} />
    {!first && campaign}
    {site !== "workshop" && <SiteStyles {...context} key={site} site={site} />}
    {!meeting && habitat}
  </>;
}

function isCampaignOutcome(row: Forecast) {
  switch (row.kind) {
    case "harvest": return row.target !== "berries" && row.target !== "luminous";
    case "discovery": return row.target !== "luminous_plants" && row.target !== "invention";
    case "expedition": case "construction": return true;
    default: return false;
  }
}

export function SitePreview({ site, pet, outcome, saving, saveError, retrySave, retryLoad, close, ...context }: ValleyContext & {
  site: ValleySite; saving: boolean; saveError: boolean; retrySave?: () => void; retryLoad?: () => void;
  close: () => void; pet?: Pet; outcome?: Forecast;
}) {
  const { locale, valley } = context;
  const heading = useId();
  const left = ["mill", "bridge", "tower", "banner", "market", "workshop"].includes(site);
  const title = pet ? petLabel(locale, valley, pet) : kingdomItems(locale)[site];
  return <section className="town-preview" aria-labelledby={heading} data-testid="kingdom-preview"
    data-left={left} data-site={site}>
    <header className="valley-preview-header">
      {!pet && site !== "castle" && valley.owned.includes(site) && <span className="valley-header-site">
        <SiteArt item={site} valley={valley} />
      </span>}
      <h2 key={pet ?? site} ref={focusSite} tabIndex={-1} id={heading}>{title}</h2>
      <button className="valley-preview-close town-small-button" type="button" data-testid="kingdom-cancel"
        onClick={close}>{t(locale, "kingdom.cancel")}</button>
    </header>
    <div className="valley-preview-body" key={pet ?? site} data-testid="valley-preview-body">
      <div className="town-preview-content">
        {retryLoad && <LoadIssue locale={locale} retry={retryLoad} />}
        <SaveIssue locale={locale} busy={saving} saveError={saveError} retrySave={retrySave} />
        {saving && <p role="status">{t(locale, "kingdom.saving")}</p>}
        {!pet && <SiteDecorations site={site} valley={valley} locale={locale} />}
        {pet ? <>
          <HabitatFriend {...context} pet={pet} />
          <HabitatTrail {...context} pet={pet} />
          <SiteLink {...context} site={site} />
        </> : <Place {...context} site={site} outcome={outcome} />}
      </div>
    </div>
  </section>;
}
