import { useId } from "react";

import type { Companion, Item, Kingdom, KingdomColor, KingdomCommand } from "../../api/kingdom";
import { kingdomItems, kingdomPets } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { PetArt } from "./PetArt";

export type Act = (command: KingdomCommand, afterSave?: () => void) => void;
export type Site = Kingdom["catalogue"][number];
const colors = ["gold", "berry", "ocean", "forest", "violet", "sunset"] satisfies KingdomColor[];
const pets = ["dragon", "fox", "owl", "turtle"] satisfies Companion[];
const habitat: Record<Companion, Item | null> = { dragon: null, fox: "garden", owl: "treehouse", turtle: "pond" };
const dragonStages = [0, 3, 10, 25] as const;
export const number = (locale: Locale, amount: number) => new Intl.NumberFormat(locale).format(amount);

export function Colors({ locale, color, busy, onChange }: {
  locale: Locale; color: KingdomColor; busy: boolean; onChange: Act;
}) {
  const labels = {
    gold: t(locale, "kingdom.color.gold"), berry: t(locale, "kingdom.color.berry"),
    ocean: t(locale, "kingdom.color.ocean"), forest: t(locale, "kingdom.color.forest"),
    violet: t(locale, "kingdom.color.violet"), sunset: t(locale, "kingdom.color.sunset"),
  };
  return <fieldset className="kd-fieldset town-colors" disabled={busy}>
    <legend>{t(locale, "kingdom.colors")}</legend>
    <div className="town-swatches">
      {colors.map((option) => <button key={option} data-color={option} data-testid={`kingdom-color-${option}`}
        className="town-swatch" type="button" aria-pressed={option === color}
        onClick={() => onChange({ action: "color", value: option })}>
        <svg aria-hidden="true" viewBox="0 0 30 33" width="27" height="30">
          <path d="M5 31V2m1 1h21l-5 7 5 7H6" fill="var(--swatch)" stroke="#65492d"
            strokeWidth="2" strokeLinejoin="round" />
          <path d="m13 8 4 2-4 3Z" fill="#fff5ce" />
        </svg>
        {labels[option]}
      </button>)}
    </div>
  </fieldset>;
}

export type Light = "sun" | "sunset" | "winter";

export function Personalize({ locale, color, busy, act, replay, light, setLight }: {
  locale: Locale; color: KingdomColor; busy: boolean; act: Act; replay: () => void;
  light: Light; setLight: (value: Light) => void;
}) {
  const views = { sun: t(locale, "kingdom.sun"), sunset: t(locale, "kingdom.dusk"), winter: t(locale, "kingdom.snow") };
  return <div className="town-panel town-personalize">
    <Colors locale={locale} color={color} busy={busy} onChange={act} />
    <fieldset className="kd-fieldset town-colors">
      <legend>{t(locale, "kingdom.light")}</legend>
      <div className="town-swatches">
        {(["sun", "sunset", "winter"] as const).map((value) =>
          <button key={value} type="button" className="town-small-button" aria-pressed={light === value}
            data-testid={`kingdom-${value}`} onClick={() => setLight(value)}>{views[value]}</button>)}
      </div>
    </fieldset>
    <button className="town-small-button" type="button" disabled={busy} data-testid="kingdom-story-replay" onClick={replay}>
      {t(locale, "kingdom.storyReplay")}
    </button>
  </div>;
}

function DragonProgress({ locale, lessons }: { locale: Locale; lessons: number }) {
  const stage = dragonStages.filter((threshold) => lessons >= threshold).at(-1) ?? 0;
  const next = dragonStages.find((threshold) => lessons < threshold);
  const title = { 0: t(locale, "kingdom.dragon.0"), 3: t(locale, "kingdom.dragon.3"),
    10: t(locale, "kingdom.dragon.10"), 25: t(locale, "kingdom.dragon.25") };
  return <div className="town-dragon-progress" data-testid="kingdom-dragon-progress">
    <strong>{title[stage]}</strong>
    <span>{t(locale, "kingdom.lessonTotal").replace("{count}", number(locale, lessons))}</span>
    <span>{next === undefined ? t(locale, "kingdom.dragonGrown")
      : t(locale, "kingdom.dragonNext").replace("{lessons}", number(locale, next))}</span>
  </div>;
}

export function Companions({ locale, kingdom, busy, act, select }: {
  locale: Locale; kingdom: Kingdom; busy: boolean; act: Act; select: (item: Item) => void;
}) {
  const heading = useId();
  const names = kingdomPets(locale);
  const items = kingdomItems(locale);
  return <section className="town-panel" aria-labelledby={heading}>
    <h2 id={heading}>{t(locale, "kingdom.companions")}</h2>
    <p>{t(locale, "kingdom.companionIntro")}</p>
    <div className="town-pets">
      {pets.map((pet) => {
        const requires = habitat[pet];
        const locked = requires !== null && !kingdom.owned.includes(requires);
        const favorite = kingdom.companion === pet;
        return <article className="town-pet" data-favorite={favorite} key={pet}>
          <div className="town-pet-art" aria-hidden="true"><PetArt pet={pet} lessons={kingdom.lessons} /></div>
          <strong>{names[pet]}</strong>
          {pet === "dragon" && <DragonProgress locale={locale} lessons={kingdom.lessons} />}
          {locked ? <button className="town-small-button" type="button" aria-disabled={busy} onClick={() => select(requires)}
            data-testid={`kingdom-pet-${pet}`}>
            {t(locale, "kingdom.habitatClue").replace("{item}", items[requires])}
          </button> : <button className="town-small-button" type="button" disabled={busy}
            aria-pressed={favorite} data-testid={`kingdom-pet-${pet}`}
            onClick={() => act({ action: "companion", value: pet })}>
            {favorite ? t(locale, "kingdom.favoriteActive") : t(locale, "kingdom.favorite")}
          </button>}
        </article>;
      })}
    </div>
  </section>;
}

export function GoalPanel({ locale, kingdom, busy, act, select }: {
  locale: Locale; kingdom: Kingdom; busy: boolean; act: Act; select: (item: Item) => void;
}) {
  const heading = useId();
  const goal = kingdom.catalogue.find(({ item }) => item === kingdom.goal);
  const saved = goal ? Math.min(kingdom.balance, goal.price) : 0;
  const items = kingdomItems(locale);
  return <section className="town-panel town-goal" aria-labelledby={heading} data-testid="kingdom-goal-progress">
    <h2 id={heading}>{t(locale, "kingdom.goalTitle")}</h2>
    {goal ? <>
      <strong>{items[goal.item]}</strong>
      <progress value={saved} max={goal.price} aria-labelledby={heading} />
      <p>{t(locale, "kingdom.saved").replace("{saved}", number(locale, saved))
        .replace("{price}", number(locale, goal.price))}</p>
      {goal.requires && !kingdom.owned.includes(goal.requires) && <p>
        {t(locale, "kingdom.requirement").replace("{item}", items[goal.requires])}
      </p>}
      <div className="town-actions">
        <button className="kd-button" type="button" aria-disabled={busy} onClick={() => select(goal.item)}>{t(locale, "kingdom.seeSite")}</button>
        <button className="town-small-button" type="button" disabled={busy} data-testid="kingdom-clear-goal"
          onClick={() => act({ action: "goal", value: "" })}>{t(locale, "kingdom.clearGoal")}</button>
      </div>
    </> : <p>{t(locale, "kingdom.noGoal")}</p>}
    <p className="town-quiet">{t(locale, "kingdom.noRush")}</p>
  </section>;
}

export function Sites({ locale, kingdom, onSelect, busy }: {
  locale: Locale; kingdom: Kingdom; onSelect: (item: Item) => void; busy: boolean;
}) {
  const heading = useId();
  const items = kingdomItems(locale);
  return <section className="town-panel" aria-labelledby={heading}>
    <h2 id={heading}>{t(locale, "kingdom.sites")}</h2>
    <p>{t(locale, "kingdom.sitesHelp")}</p>
    <ul className="town-sites">
      {kingdom.catalogue.map(({ item, price }) => <li key={item}>
        <button className="town-small-button" type="button" aria-disabled={busy}
          data-testid={`kingdom-item-${item}`} onClick={() => onSelect(item)}>
          <strong>{items[item]}</strong>
          <span>{kingdom.owned.includes(item) ? t(locale, "kingdom.restored")
            : t(locale, "kingdom.embers").replace("{amount}", number(locale, price))}</span>
        </button>
      </li>)}
    </ul>
  </section>;
}
