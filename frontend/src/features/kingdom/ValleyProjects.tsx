import type { Pet, ValleySite } from "../../api/valley";
import { kingdomItems, kingdomPets } from "../../shared/i18n/kingdomLabels";
import { t } from "../../shared/i18n/messages";
import { cropLabels, keepsakeLabels, studyLabels, turnLabel } from "../../shared/i18n/valleyLabels";
import { homes, offersFor } from "../../shared/valleyPlan";
import { Basket, OfferButton, SiteLink, type ValleyContext } from "./ValleyActions";
import { ExpeditionArt, PlotArt, StudyArt } from "./ValleyIllustrations";

export function Garden(context: ValleyContext) {
  const { locale, valley, select } = context;
  const { crop } = valley;
  if (crop && crop.target !== "berries" && crop.target !== "luminous") return null;
  const firstBed = (action: "plant" | "harvest", target: string) =>
    offersFor(valley, action, target).find(({ command }) => !command.choice);
  const ready = Boolean(crop && crop.due_turn <= valley.turn);
  return <section className="valley-station garden-planter" data-station="garden">
    <div className="valley-station-hero">
      <PlotArt stage={!crop ? "seed" : ready ? crop.target : "growing"} />
      <div>
        <strong>{crop ? cropLabels(locale)[crop.target] : t(locale, "valley.gardenEmpty")}</strong>
        {crop && <p>{ready ? t(locale, "valley.gardenReady") : turnLabel(locale, crop.due_turn - valley.turn)}</p>}
      </div>
    </div>
    {crop && !ready && <p className="town-quiet">{t(locale, "valley.parked")}</p>}
    {crop ? (ready && <OfferButton {...context} offer={firstBed("harvest", crop.target)} primary />)
      : <div className="valley-choices">
        <OfferButton {...context} offer={firstBed("plant", "berries")} primary />
        {valley.owned.includes("garden") && (valley.discoveries.luminous_plants !== undefined
          ? <OfferButton {...context} offer={firstBed("plant", "luminous")} />
          : <SiteLink locale={locale} site="lab" select={select}>{t(locale, "valley.study.luminous_plants")}</SiteLink>)}
      </div>}
    {valley.garden_light && <p className="valley-pill">{t(locale, "valley.light")}</p>}
    <Basket locale={locale} valley={valley} />
  </section>;
}

export function Lab(context: ValleyContext) {
  const { locale, valley, select } = context;
  const { study, discoveries } = valley;
  const studies = ["luminous_plants", "invention"] as const;
  const active = study?.target;
  if (active && active !== "luminous_plants" && active !== "invention") return null;
  const found = studies.filter((project) => discoveries[project] !== undefined)
    .sort((a, b) => discoveries[b]! - discoveries[a]!);
  const labels = studyLabels(locale);
  const remaining = study ? study.due_turn - valley.turn : 0;
  const heading = study ? t(locale, "valley.researchActive", { what: labels[study.target] })
    : found.length === studies.length ? t(locale, "valley.researchDone")
    : found[0] ? t(locale, "valley.researchSuccess", { what: labels[found[0]] })
    : t(locale, "valley.researchChoice");
  const unlocks = {
    luminous_plants: t(locale, "valley.unlock.luminous_plants"),
    invention: t(locale, "valley.unlock.invention"),
  };
  return <section className="valley-station" data-station="lab">
    <div className="valley-station-hero" role="status">
      <StudyArt done={!study && found.length > 0} />
      <div><strong>{heading}</strong>
        {study && <p>{remaining === 1 ? t(locale, "valley.finishOne")
          : t(locale, "valley.finishMany", { count: remaining })}</p>}
      </div>
    </div>
    {active && <p>{unlocks[active]}</p>}
    {!study && studies.filter((project) => discoveries[project] === undefined).map((project) => {
      const offer = offersFor(valley, "research", project)[0];
      return <div className="valley-choice" key={project}>
        <OfferButton {...context} offer={offer} primary label={offer?.blocked
          ? found.length ? t(locale, "valley.nextStudy", { what: labels[project] }) : labels[project]
          : t(locale, "valley.startStudy", { what: labels[project] })} />
        {offer?.blocked === "insufficient_embers" && <p>{t(locale, "valley.earnResearch")}</p>}
        <p>{unlocks[project]}</p>
      </div>;
    })}
    {found.map((project) => <div className="valley-choice" key={project} data-discovered="true">
      <strong>{t(locale, "valley.discovery")}{t(locale, "valley.divider")}{labels[project]}</strong>
      <p>{unlocks[project]}</p>
      <div className="valley-choices">
        {project === "luminous_plants" && <SiteLink locale={locale} site="garden" select={select} />}
        <SiteLink locale={locale} site="workshop" select={select} />
      </div>
    </div>)}
  </section>;
}

function RangerTrip({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { locale, valley, select } = context;
  const { trip } = valley;
  if (!trip) return null;
  const ready = trip.due_turn <= valley.turn;
  const collect = offersFor(valley, "collect", trip.target)[0];
  return <section className="valley-station" data-station="ranger">
    <div className="valley-station-hero">
      <ExpeditionArt ready={ready} />
      <div>
        <strong>{ready ? t(locale, "valley.rangerReady") : t(locale, "valley.rangerWaiting")}</strong>
        <p>{trip.target === "dragon" && !trip.keepsake ? t(locale, "valley.eggReturn") : kingdomPets(locale)[trip.target]}
          {trip.keepsake && <>{t(locale, "valley.divider")}{keepsakeLabels(locale)[trip.keepsake]}</>}</p>
        {!ready && <p>{turnLabel(locale, trip.due_turn - valley.turn)}</p>}
      </div>
    </div>
    {ready && (collect?.site === site ? <OfferButton {...context} offer={collect} primary />
      : collect?.site && <SiteLink locale={locale} site={collect.site} select={select} />)}
  </section>;
}

export function HabitatTrail({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley, select } = context;
  const search = offersFor(valley, "search", pet)[0];
  if (!search || valley.beds[pet] || valley.encounters.includes(pet) || search.blocked === "item_locked") return null;
  if (valley.expedition) {
    const destination = offersFor(valley, "campaign", valley.expedition.target)
      .find(offer => offer.command.choice === "collect")?.site;
    return <div className="valley-choice">
      <p>{t(locale, "valley.tripBusy")}</p>
      {destination && destination !== homes[pet] && <SiteLink locale={locale} site={destination} select={select} />}
    </div>;
  }
  if (valley.trip) {
    if (!valley.trip.keepsake && valley.trip.target === pet) return <RangerTrip {...context} site={homes[pet]} />;
    const active = valley.trip.keepsake ? "ranger_lodge" : homes[valley.trip.target];
    return <div className="valley-choice">
      <p>{t(locale, "valley.tripBusy")}</p>
      <SiteLink locale={locale} site={active} select={select} />
    </div>;
  }
  return <section className="valley-station" data-station="ranger">
    <div className="valley-station-hero">
      <ExpeditionArt ready={false} />
      <p>{pet === "dragon" ? t(locale, "valley.eggTrip") : t(locale, "valley.tracks")}</p>
    </div>
    <OfferButton {...context} offer={search} primary />
  </section>;
}

export function Ranger(context: ValleyContext) {
  const { locale, valley, select } = context;
  const trips = offersFor(valley, "outing");
  const accessible = trips.filter(({ command }) => valley.owned.includes(homes[command.target]));
  const shown = accessible.length ? accessible : trips.filter(({ command }) => command.target === "fox");
  const keepsakes = Object.entries(valley.keepsakes);
  return <>
    {valley.trip ? <RangerTrip {...context} site="ranger_lodge" /> : !valley.expedition && <section className="valley-station" data-station="ranger">
      <div className="valley-station-hero"><ExpeditionArt ready={false} /><p>{t(locale, "valley.projectFree")}</p></div>
      {shown.map((offer) => <div className="valley-choice" key={offer.command.target}>
        <strong>{t(locale, "valley.house", { where: kingdomItems(locale)[homes[offer.command.target]] })}</strong>
        <OfferButton {...context} offer={offer} />
      </div>)}
      {!valley.beds.fox && !valley.encounters.includes("fox") && <SiteLink locale={locale} site="garden" select={select}>
        {t(locale, "kingdom.habitatClue", { item: kingdomItems(locale).garden })}
      </SiteLink>}
    </section>}
    <section className="valley-shelf">
      <h3>{t(locale, "valley.collection")}</h3>
      {!keepsakes.length && <p>{t(locale, "valley.noSouvenirs")}</p>}
      <ul>{keepsakes.map(([pet, entry]) => <li key={pet} data-keepsake={entry.kind}>
        <strong>{t(locale, "valley.times", { what: keepsakeLabels(locale)[entry.kind], count: entry.count })}</strong>
        <SiteLink locale={locale} site={homes[pet as Pet]} select={select} />
      </li>)}</ul>
    </section>
  </>;
}
