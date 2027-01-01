import { useState } from "react";

import type { Pet } from "../../api/valley";
import { kingdomItems, kingdomPets } from "../../shared/i18n/kingdomLabels";
import { t } from "../../shared/i18n/messages";
import { nameLabels, toyLabels } from "../../shared/i18n/valleyLabels";
import { homes, offersFor, visiblePets } from "../../shared/valleyPlan";
import { PetArt } from "./PetArt";
import { Basket, OfferButton, petLabel, SiteLink, type ValleyContext } from "./ValleyActions";
import { EggArt, NameCrest, PetProp } from "./ValleyIllustrations";
import "./care.css";

const pets = Object.keys(homes) as Pet[];

function DragonStage({ locale, growth }: Pick<ValleyContext, "locale"> & { growth: number }) {
  const stage = growth >= 25 ? t(locale, "kingdom.dragon.25") : growth >= 10 ? t(locale, "kingdom.dragon.10")
    : growth >= 3 ? t(locale, "kingdom.dragon.3") : t(locale, "kingdom.dragon.0");
  return <p>{growth >= 25 ? t(locale, "kingdom.dragonGrown") : stage}</p>;
}

export function Friends(context: ValleyContext) {
  const { locale, valley, select, visit } = context;
  const ordered = [...valley.encounters, ...visiblePets(valley).filter((pet) => !valley.encounters.includes(pet))];
  return <section className="town-panel">
    <h2>{t(locale, "kingdom.companions")}</h2>
    <p>{t(locale, "kingdom.companionIntro")}</p>
    <div className="town-pets">
      {ordered.map((pet) => {
        const friend = valley.beds[pet];
        const waiting = valley.encounters.includes(pet);
        const label = petLabel(locale, valley, pet);
        return <button type="button" className="town-pet" data-favorite={valley.companion === pet} key={pet}
          data-testid={`kingdom-pet-${pet}`} onClick={() => (friend || waiting) && visit ? visit(pet) : select(homes[pet])}>
          <span className="town-pet-art" aria-hidden="true">
            {waiting && pet === "dragon" ? <EggArt /> : <PetArt pet={pet} growth={friend?.growth ?? 0} />}
          </span>
          <strong>{kingdomPets(locale)[pet]}</strong>
          <span>
            {waiting ? t(locale, "valley.meet") : friend
              ? t(locale, "valley.petOpen", { what: label }) : t(locale, "kingdom.seeSite")}
          </span>
        </button>;
      })}
    </div>
  </section>;
}

function Naming({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley, busy, act } = context;
  const [picked, choose] = useState<string>();
  const names = offersFor(valley, "welcome", pet);
  const choice = names.find(({ command }) => command.choice === picked);
  const returning = Boolean(valley.beds[pet]);
  const prompt = returning ? t(locale, "valley.nameReturning") : t(locale, "valley.namePrompt");
  const chosen = choice && nameLabels(locale)[choice.command.choice];
  const confirm = chosen
    ? returning ? t(locale, "valley.nameSave", { what: chosen }) : t(locale, "valley.nameConfirm", { what: chosen })
    : t(locale, "valley.action.welcome");
  return <section className="valley-naming" data-testid="valley-naming">
    <div className="valley-friend-portrait">
      {pet === "dragon" && !returning ? <EggArt /> : <PetArt pet={pet} growth={valley.beds[pet]?.growth ?? 0} />}
    </div>
    <div className="valley-choice">
      <h3>{kingdomPets(locale)[pet]}</h3>
      {pet === "dragon" && !returning && <p>{t(locale, "valley.egg")}</p>}
      <div role="group" aria-label={prompt}>
        <p>{prompt}</p>
        <div className="valley-name-options">
          {names.map(({ command }) => <button key={command.choice} type="button" className="town-small-button"
            aria-pressed={picked === command.choice} disabled={busy} onClick={() => choose(command.choice)}
            data-testid={`valley-name-${command.choice}`}>
            <NameCrest name={command.choice} />{nameLabels(locale)[command.choice]}
          </button>)}
        </div>
      </div>
      <button className="kd-button valley-action" type="button" disabled={busy || !choice} data-testid="valley-welcome"
        onClick={() => choice && act(choice)}>
        {confirm}
      </button>
    </div>
  </section>;
}

function Snacks({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley, act, select, busy } = context;
  const snacks = offersFor(valley, "feed", pet).filter(({ blocked }) => !blocked);
  const ripe = offersFor(valley, "harvest", "berries").find((offer) => !offer.blocked && !offer.price);
  function pickAndFeed() {
    if (!ripe) return;
    act(ripe, (updated) => {
      const feed = offersFor(updated, "feed", pet).find(({ command }) => command.choice === "berries");
      if (feed && !feed.blocked && !feed.price) act(feed);
    });
  }
  return <>
    <div className="valley-choices care-snacks">
      {ripe && <button className="town-small-button" type="button" onClick={pickAndFeed} disabled={busy}
        data-testid={`valley-pick-feed-${pet}`}>{t(locale, "valley.pickFeed")}</button>}
      {snacks.map((offer) => <OfferButton key={offer.command.choice} {...context} offer={offer} />)}
    </div>
    <Basket locale={locale} valley={valley} />
    {!snacks.length && !ripe && <><p>{t(locale, "valley.foodNext")}</p><div className="valley-choices">
      <SiteLink locale={locale} site="garden" select={select} /><SiteLink locale={locale} site="mill" select={select} />
    </div></>}
  </>;
}

function Poses({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley, busy, act } = context;
  const friend = valley.beds[pet];
  const poses = offersFor(valley, "pose", pet).filter((offer) => !offer.blocked);
  return <>
    {poses.length > 0 && <fieldset className="kd-fieldset" disabled={busy}>
      <legend>{t(locale, "valley.pose")}</legend>
      <div className="valley-choices">
        {poses.map((offer) => <button key={offer.command.choice} type="button" className="town-small-button"
          data-testid={`valley-pose-${pet}-${offer.command.choice}`} onClick={event => {
            const scene = event.currentTarget.closest(".valley-care")?.querySelector(".valley-friend-portrait");
            act(offer, () => scene?.scrollIntoView({ block: "nearest" }));
          }}
          aria-pressed={friend?.pose === offer.command.choice}>
          {offer.command.choice === "first" ? t(locale, "valley.pose.first")
            : pet === "bat" ? t(locale, "valley.pose.hang") : t(locale, "valley.pose.second")}
        </button>)}
      </div>
    </fieldset>}
  </>;
}

function Hangouts({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley, busy, act } = context;
  const friend = valley.beds[pet];
  const hangouts = offersFor(valley, "hangout", pet).filter((offer) => !offer.blocked);
  return <>
    {hangouts.length > 0 && <details className="valley-style">
      <summary>{t(locale, "valley.hangout", { where: kingdomItems(locale)[friend?.hangout ?? homes[pet]] })}</summary>
      <div className="valley-choices">{hangouts.map((offer) =>
        <button key={offer.command.choice} type="button" className="town-small-button"
          data-testid={`valley-hangout-${pet}-${offer.command.choice}`} disabled={busy} onClick={() => act(offer)}
          aria-pressed={friend?.hangout === offer.command.choice}>{kingdomItems(locale)[offer.command.choice]}</button>)}
      </div>
    </details>}
  </>;
}

function Toys({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley, select } = context;
  const friend = valley.beds[pet];
  if (!friend) return null;
  const options = [...offersFor(valley, "choose_toy", pet), ...offersFor(valley, "buy_toy", pet)]
    .filter(({ command, blocked }) => command.choice !== friend.toy && (!blocked || blocked === "insufficient_embers"));
  return <div className="valley-choice care-toys">
    {friend.toy && <strong>{t(locale, "valley.activeToy", { what: toyLabels(locale)[friend.toy] })}</strong>}
    <div className="valley-choices">
      {options.map((offer) => <OfferButton {...context} key={offer.command.choice} offer={offer} />)}
    </div>
    {friend.bed ? <p>{t(locale, "valley.bedOwned")}</p> : <SiteLink locale={locale} site="sanctuary" select={select} />}
    <p className="town-quiet">{t(locale, "valley.toysNext")}</p>
    <div className="valley-choices">
      <SiteLink locale={locale} site="market" select={select} /><SiteLink locale={locale} site="workshop" select={select} />
    </div>
  </div>;
}

function Care({ pet, ...context }: ValleyContext & { pet: Pet }) {
  const { locale, valley } = context;
  const friend = valley.beds[pet];
  const [cycleAtArrival] = useState(friend?.care_cycle);
  if (!friend) return null;
  const active = valley.companion === pet;
  const next = [3, 10, 25].find((threshold) => threshold > friend.growth);
  const reaction = friend.care_cycle !== cycleAtArrival ? friend.reaction : null;
  const reactions = { fed: t(locale, "valley.reaction.fed"), played: t(locale, "valley.reaction.played") };
  return <section className="valley-care" data-testid={`valley-care-${pet}`}>
    <div className="valley-friend-portrait" data-reaction={reaction} data-pose={friend.pose} data-species={pet}
      data-toy={friend.toy} data-grown={friend.growth >= 25}>
      {pet === "bat" ? <img key={friend.care_cycle} className="bat-scene" alt=""
        src={friend.pose === "second" ? new URL("./art/bat-hang.webp", import.meta.url).href
          : new URL("./art/bat-flying.webp", import.meta.url).href} /> : <>
      <div className="valley-pet-expression" key={friend.care_cycle}>
        <PetArt pet={pet} growth={friend.growth} reaction={reaction} sleeping={friend.bed} />
      </div>
      <PetProp key={`prop-${friend.care_cycle}`} toy={friend.toy} bed={friend.bed} />
      {reaction === "fed" && <img className="valley-bite" alt="" src={new URL("./art/bite.webp", import.meta.url).href} />}
      {friend.growth >= 25 && friend.name && <span className="valley-crest"><NameCrest name={friend.name} /></span>}
      </>}
    </div>
    <div className="valley-choice care-actions">
      <Poses {...context} pet={pet} />
      <div className="valley-title-line care-stats">
        <h3>{petLabel(locale, valley, pet)}</h3>
        {active && <span className="valley-pill">{t(locale, "kingdom.favoriteActive")}</span>}
        <p data-testid="valley-growth">{t(locale, "valley.growth", { now: friend.growth, max: 25 })}</p>
      </div>
      <progress className="valley-growth" max={25} value={friend.growth} aria-label={kingdomPets(locale)[pet]} />
      {pet === "dragon" && <DragonStage locale={locale} growth={friend.growth} />}
      {next !== undefined && <p className="town-quiet">{t(locale, "valley.growthStage", { count: next })}</p>}
      <p role="status" className="valley-reaction">{reaction && <span key={friend.care_cycle}>{reactions[reaction]}</span>}</p>
      <OfferButton {...context} offer={offersFor(valley, "play", pet)[0]} primary
        label={friend.toy ? t(locale, "valley.playToy", { what: toyLabels(locale)[friend.toy] }) : undefined} />
      <Snacks {...context} pet={pet} />
      {!active && <OfferButton {...context} offer={offersFor(valley, "companion", pet)[0]} />}
      <Hangouts {...context} pet={pet} />
      <Toys {...context} pet={pet} />
    </div>
  </section>;
}

export function HabitatFriend({ pet, ...context }: ValleyContext & { pet: Pet }) {
  if (offersFor(context.valley, "welcome", pet).length) return <Naming pet={pet} {...context} />;
  if (context.valley.beds[pet]) return <Care pet={pet} {...context} />;
  return null;
}

export function FriendShop({ shop, ...context }: ValleyContext & { shop: "sanctuary" | "workshop" | "market" }) {
  const { locale, valley, select, busy } = context;
  const saved = pets.filter((pet) => Boolean(valley.beds[pet]));
  const [picked, setPicked] = useState<Pet>();
  const pet = picked ?? valley.companion ?? saved[0];
  if (!pet) return <div className="valley-choice">
    <p>{t(locale, "valley.chooseFriend")}</p>
    <SiteLink locale={locale} site="nest" select={select} />
  </div>;
  const friend = valley.beds[pet];
  const options = shop === "sanctuary" ? offersFor(valley, "buy_bed", pet)
    : offersFor(valley, "buy_toy", pet).filter(({ site }) => site === shop);
  return <section className="valley-station" data-station="shop">
    <div className="valley-station-hero">
      <PetArt pet={pet} growth={friend?.growth ?? 0} />
      <strong>{t(locale, "valley.craftFor", { what: petLabel(locale, valley, pet) })}</strong>
    </div>
    {saved.length > 1 && <div className="valley-choices">
      {saved.map((option) => <button key={option} type="button" className="town-small-button"
        aria-pressed={pet === option} disabled={busy} onClick={() => setPicked(option)}>{petLabel(locale, valley, option)}</button>)}
    </div>}
    {shop === "sanctuary" && friend?.bed && <p>{t(locale, "valley.bedOwned")}</p>}
    {options.map((offer) => <OfferButton key={offer.command.choice} {...context} offer={offer} primary />)}
    <button className="town-small-button" type="button" onClick={() => context.visit ? context.visit(pet) : select(homes[pet])}>
      {t(locale, "valley.petOpen", { what: petLabel(locale, valley, pet) })}
    </button>
  </section>;
}
