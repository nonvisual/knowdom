import { useId, type RefCallback } from "react";

import type { Item, Kingdom } from "../../api/kingdom";
import { kingdomItems } from "../../shared/i18n/kingdomLabels";
import { t, type Locale } from "../../shared/i18n/messages";
import { focusScreen } from "../../shared/ui/focusScreen";
import { SiteArt } from "./Buildings";
import { number, type Act, type Site } from "./KingdomPanels";

function details(locale: Locale): Record<Item, string> {
  return {
    flowers: t(locale, "kingdom.detail.flowers"), banner: t(locale, "kingdom.detail.banner"),
    bridge: t(locale, "kingdom.detail.bridge"), garden: t(locale, "kingdom.detail.garden"),
    nest: t(locale, "kingdom.detail.nest"), pond: t(locale, "kingdom.detail.pond"),
    treehouse: t(locale, "kingdom.detail.treehouse"), mill: t(locale, "kingdom.detail.mill"),
    sanctuary: t(locale, "kingdom.detail.sanctuary"), tower: t(locale, "kingdom.detail.tower"),
    market: t(locale, "kingdom.detail.market"), castle: t(locale, "kingdom.detail.castle"),
  };
}

export function SitePreview({ locale, kingdom, site, busy, saveError, act, close, attach, select }: {
  locale: Locale; kingdom: Kingdom; site: Site; busy: boolean; saveError: boolean; act: Act; close: () => void;
  attach: RefCallback<HTMLDialogElement>; select: (item: Item) => void;
}) {
  const heading = useId();
  const owned = kingdom.owned.includes(site.item);
  const missing = site.requires && !kingdom.owned.includes(site.requires) ? site.requires : null;
  const remaining = kingdom.balance - site.price;
  const canBuy = !owned && !missing && remaining >= 0;
  const items = kingdomItems(locale);
  const left = ["mill", "bridge", "tower", "banner", "market"].includes(site.item);
  return <dialog className="town-preview" ref={attach} aria-labelledby={heading} data-testid="kingdom-preview"
    data-left={left}
    onCancel={(event) => { event.stopPropagation(); event.preventDefault(); close(); }}>
    <div className="town-preview-art"><SiteArt item={site.item} owned /></div>
    <div className="town-preview-content">
      <h2 key={site.item} ref={focusScreen} tabIndex={-1} id={heading}>{items[site.item]}</h2>
      <p>{details(locale)[site.item]}</p>
      {owned ? <p role="status">{t(locale, "kingdom.restored")}</p> : <dl className="town-price">
        <div><dt>{t(locale, "kingdom.price")}</dt>
          <dd>{t(locale, "kingdom.embers").replace("{amount}", number(locale, site.price))}</dd></div>
        {remaining >= 0 && <div><dt>{t(locale, "kingdom.after")}</dt>
          <dd>{t(locale, "kingdom.embers").replace("{amount}", number(locale, remaining))}</dd></div>}
      </dl>}
      {missing && !owned && <button className="town-small-button" type="button" disabled={busy}
        onClick={() => select(missing)}>
        {t(locale, "kingdom.requirement").replace("{item}", items[missing])}
      </button>}
      {remaining < 0 && !owned && <p>{t(locale, "kingdom.shortfall").replace("{amount}", number(locale, -remaining))}</p>}
      {saveError && <p role="alert" className="kd-form-error">{t(locale, "kingdom.saveError")}</p>}
      {busy && <p role="status">{t(locale, "kingdom.saving")}</p>}
      <div className="town-actions">
        {canBuy && <button className="kd-button" type="button" disabled={busy} data-testid="kingdom-confirm"
          onClick={() => act({ action: "buy", value: site.item })}>{t(locale, "kingdom.confirm")}</button>}
        {!owned && <button className="town-small-button" type="button" disabled={busy || kingdom.goal === site.item}
          data-testid="kingdom-set-goal" onClick={() => act({ action: "goal", value: site.item })}>
          {kingdom.goal === site.item ? t(locale, "kingdom.alreadyGoal") : t(locale, "kingdom.setGoal")}
        </button>}
        <button className="town-small-button" type="button" data-testid="kingdom-cancel"
          onClick={close}>{owned || busy ? t(locale, "kingdom.backToTown") : t(locale, "kingdom.cancel")}</button>
      </div>
    </div>
  </dialog>;
}
