import { useState } from "react";

import type { Finish, ValleySite } from "../../api/valley";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t } from "../../shared/i18n/messages";
import { finishLabels } from "../../shared/i18n/valleyLabels";
import { offersFor } from "../../shared/valleyPlan";
import { SiteArt } from "./Buildings";
import { Basket, OfferButton, SiteLink, type ValleyContext } from "./ValleyActions";
import { FriendShop } from "./ValleyFriends";
import { PlotArt } from "./ValleyIllustrations";

export function SiteStyles({ site, ...context }: ValleyContext & { site: ValleySite }) {
  const { locale, valley, busy, select } = context;
  const saved = valley.styles[site];
  const level = saved?.level ?? 1;
  const current = saved?.finish ?? "original";
  const [picked, choose] = useState<Finish>();
  const [previewUpgrade, setPreviewUpgrade] = useState(false);
  const finish = picked ?? current;
  const upgrade = offersFor(valley, "upgrade", site).find(({ command }) => command.choice === "");
  const previewLevel = level === 1 && previewUpgrade ? 2 : level;
  const finishes = [...offersFor(valley, "finish", site), ...offersFor(valley, "buy_finish", site)]
    .filter(({ blocked }) => blocked !== "item_locked");
  const selected = finishes.find(({ command }) => command.choice === finish);
  return <details className="valley-style" data-testid="valley-style">
    <summary>{t(locale, "valley.level", { count: level })}{t(locale, "valley.divider")}{finishLabels(locale)[current]}</summary>
    <div className="valley-choice">
      <p>{t(locale, "valley.styleHint")}</p>
      <div className="valley-style-preview" data-testid="valley-style-preview" data-level={previewLevel}
        data-finish={finish}>
        <SiteArt item={site} owned level={previewLevel} finish={finish} shape={valley.designs[site]} />
      </div>
      {level === 1 && upgrade && <div className="valley-choices">
        <button type="button" className="town-small-button" disabled={busy} aria-pressed={previewUpgrade}
          data-testid="valley-preview-upgrade" onClick={() => setPreviewUpgrade(!previewUpgrade)}>
          {t(locale, "valley.preview")}
        </button>
        {previewUpgrade && <OfferButton {...context} offer={upgrade} />}
      </div>}
      <fieldset className="kd-fieldset">
        <legend>{t(locale, "valley.finishes")}</legend>
        <div className="valley-choices">
          {finishes.map(({ command }) => {
            return <button key={command.choice} type="button" className="town-small-button valley-finish-sample"
              data-finish={command.choice} aria-pressed={finish === command.choice} disabled={busy}
              onClick={() => choose(command.choice)} data-testid={`valley-finish-preview-${command.choice}`}>
              {finishLabels(locale)[command.choice]}
            </button>;
          })}
        </div>
      </fieldset>
      {finish !== current && <OfferButton {...context} offer={selected}
        label={t(locale, "valley.applyFinish")} />}
      {!valley.owned.includes("workshop") && <SiteLink locale={locale} site="workshop" select={select} />}
    </div>
  </details>;
}

export function Workshop(context: ValleyContext) {
  const { locale, valley, select } = context;
  const light = offersFor(valley, "light")[0];
  const names = kingdomItems(locale);
  const [item, setItem] = useState<ValleySite>("workshop");
  return <>
    <section className="valley-station" data-station="light">
      <div className="valley-station-hero">
        <PlotArt stage="light" />
        <strong>{t(locale, "valley.light")}</strong>
      </div>
      {!valley.garden_light && <p>{t(locale, "valley.lightRecipe")}</p>}
      <Basket locale={locale} valley={valley} />
      <OfferButton {...context} offer={light} primary />
      {light?.blocked === "supplies_missing" && <SiteLink locale={locale} site="garden" select={select} />}
      {valley.garden_light && <SiteLink locale={locale} site="garden" select={select} />}
    </section>
    <FriendShop {...context} shop="workshop" />
    <div className="valley-choice">
      <label className="kd-field kd-field-label">
        {t(locale, "valley.styleSite")}
        <select className="kd-text-input" value={item} onChange={(event) => {
          const target = valley.owned.find((site) => site === event.currentTarget.value);
          if (target) setItem(target);
        }}>
          {valley.owned.map((site) => <option key={site} value={site}>{names[site]}</option>)}
        </select>
      </label>
      <SiteStyles {...context} key={item} site={item} />
    </div>
  </>;
}

export function Mill(context: ValleyContext) {
  const { locale, valley, select } = context;
  const treat = offersFor(valley, "make_treat")[0];
  return <section className="valley-station" data-station="garden">
    <Basket locale={locale} valley={valley} />
    <OfferButton {...context} offer={treat} primary />
    {treat?.blocked === "supplies_missing" && <SiteLink locale={locale} site="garden" select={select} />}
  </section>;
}
