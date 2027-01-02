import { useId } from "react";

import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { forestSites, offersFor, readyAt, restoration, waitingAt } from "../../shared/valleyPlan";
import { OfferButton, SiteLink, type ValleyContext } from "./ValleyActions";
import { SiteArt } from "./Buildings";

export type Light = "sun" | "sunset" | "winter";
export const number = (locale: Locale, amount: number) => new Intl.NumberFormat(locale).format(amount);

export function Colors({ locale, valley, busy, act }: Omit<ValleyContext, "select">) {
  const colors = offersFor(valley, "color");
  const labels = {
    gold: t(locale, "kingdom.color.gold"), berry: t(locale, "kingdom.color.berry"),
    ocean: t(locale, "kingdom.color.ocean"), forest: t(locale, "kingdom.color.forest"),
    violet: t(locale, "kingdom.color.violet"), sunset: t(locale, "kingdom.color.sunset"),
  };
  return <fieldset className="kd-fieldset town-colors" disabled={busy}>
    <legend>{t(locale, "kingdom.colors")}</legend>
    <div className="town-swatches">
      {colors.map((offer) => {
        const option = offer.command.target;
        return <button key={option} data-color={option} data-testid={`kingdom-color-${option}`}
          className="town-swatch" type="button" aria-pressed={option === valley.color}
          disabled={option === valley.color || !!offer.blocked} onClick={() => act(offer)}>
          <svg aria-hidden="true" viewBox="0 0 30 30" width="27" height="27">
            <circle cx="15" cy="15" r="13" fill="var(--swatch)" stroke="#65492d" strokeWidth="2" />
            {option === valley.color && <path d="m8 15 5 5 9-11" fill="none" stroke="#142f2d" strokeWidth="3" />}
          </svg>
          {labels[option]}
        </button>;
      })}
    </div>
  </fieldset>;
}

export function Personalize({ replay, light, setLight, ...context }: Omit<ValleyContext, "select"> & {
  replay: () => void; light: Light; setLight: (value: Light) => void;
}) {
  const { locale, busy } = context;
  const views = { sun: t(locale, "kingdom.sun"), sunset: t(locale, "kingdom.dusk"), winter: t(locale, "kingdom.snow") };
  return <div className="town-panel town-personalize">
    <Colors {...context} />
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

export function GoalPanel(context: ValleyContext) {
  const { locale, valley, select } = context;
  const heading = useId();
  const goal = valley.goal && restoration(valley, valley.goal);
  const saved = goal ? Math.min(valley.balance, goal.price) : 0;
  const items = kingdomItems(locale);
  const missing = goal && goal.requires_sites.find((site) => !valley.owned.includes(site));
  return <section className="town-panel town-goal" aria-labelledby={heading} data-testid="kingdom-goal-progress">
    <h2 id={heading}>{t(locale, "kingdom.goalTitle")}</h2>
    {valley.goal && goal ? <>
      <strong>{items[valley.goal]}</strong>
      <progress value={saved} max={goal.price} aria-labelledby={heading} />
      <p>{t(locale, "kingdom.saved", { saved, price: goal.price })}</p>
      {missing && <SiteLink locale={locale} site={missing} select={select}>
        {t(locale, "kingdom.requirement", { item: items[missing] })}
      </SiteLink>}
      <div className="town-actions">
        <SiteLink locale={locale} site={valley.goal} select={select}>{t(locale, "kingdom.seeSite")}</SiteLink>
        <OfferButton {...context} offer={offersFor(valley, "goal", "")[0]}
          label={t(locale, "kingdom.clearGoal")} testId="kingdom-clear-goal" />
      </div>
    </> : <p>{t(locale, "kingdom.noGoal")}</p>}
    <p className="town-quiet">{t(locale, "kingdom.noRush")}</p>
  </section>;
}

export function Sites({ locale, valley, select }: ValleyContext) {
  const heading = useId();
  const items = kingdomItems(locale);
  const sites = offersFor(valley, "restore").flatMap(({ site }) => site ? [site] : []);
  if (valley.completed.survey) sites.push(...forestSites);
  const ranked = sites.sort((a, b) => Number(Boolean(readyAt(valley, b) || waitingAt(valley, b)))
    - Number(Boolean(readyAt(valley, a) || waitingAt(valley, a))));
  return <section className="town-panel" aria-labelledby={heading}>
    <h2 id={heading}>{t(locale, "kingdom.sites")}</h2>
    <p>{t(locale, "kingdom.sitesHelp")}</p>
    <ul className="town-sites">
      {ranked.map((item) => {
        const offer = restoration(valley, item);
        const tag = readyAt(valley, item) ? t(locale, "valley.ready") : waitingAt(valley, item) ? t(locale, "valley.meet")
          : valley.owned.includes(item) ? t(locale, "kingdom.restored")
            : offer && t(locale, "kingdom.embers", { amount: offer.price });
        return <li key={item}><button className="town-small-button" type="button"
          data-testid={`kingdom-item-${item}`} onClick={() => select(item)}>
          <SiteArt item={item} valley={valley} />
          <strong>{items[item]}</strong><span>{tag}</span>
        </button></li>;
      })}
    </ul>
  </section>;
}
