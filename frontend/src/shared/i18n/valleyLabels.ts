import type { Forecast, Offer } from "../valleySchema";
import { kingdomItems, kingdomPets } from "./kingdomLabels";
import { t, type Locale } from "./messages";

export function cropLabels(locale: Locale) {
  return { berries: t(locale, "valley.crop.berries"), luminous: t(locale, "valley.crop.luminous") };
}

export function studyLabels(locale: Locale) {
  return { luminous_plants: t(locale, "valley.study.luminous_plants"), invention: t(locale, "valley.study.invention") };
}

export function keepsakeLabels(locale: Locale) {
  return {
    leaf: t(locale, "valley.keepsake.leaf"), shell: t(locale, "valley.keepsake.shell"),
    feather: t(locale, "valley.keepsake.feather"), scale: t(locale, "valley.keepsake.scale"),
  };
}

export function nameLabels(locale: Locale) {
  return {
    pip: t(locale, "valley.name.pip"), moss: t(locale, "valley.name.moss"),
    clover: t(locale, "valley.name.clover"), spark: t(locale, "valley.name.spark"),
  };
}

export function finishLabels(locale: Locale) {
  return {
    original: t(locale, "valley.finish.original"), grove: t(locale, "valley.finish.grove"),
    starlight: t(locale, "valley.finish.starlight"),
  };
}

export function toyLabels(locale: Locale) {
  return {
    ball: t(locale, "valley.toy.ball"), kite: t(locale, "valley.toy.kite"), enchanted: t(locale, "valley.toy.enchanted"),
  };
}

export function outcomeLabel(locale: Locale, row: Forecast) {
  switch (row.kind) {
    case "harvest": return t(locale, "valley.outcome.harvest", { what: cropLabels(locale)[row.target] });
    case "discovery": return studyLabels(locale)[row.target];
    case "encounter": return t(locale, "valley.outcome.encounter", { what: kingdomPets(locale)[row.target] });
    case "keepsake": return t(locale, "valley.outcome.keepsake", { what: keepsakeLabels(locale)[row.target] });
  }
}

function specialOfferLabel(locale: Locale, action: Offer["command"]["action"]) {
  switch (action) {
    case "collect": return t(locale, "valley.action.collect");
    case "welcome": return t(locale, "valley.action.welcome");
    case "companion": return t(locale, "valley.action.companion");
    case "upgrade": return t(locale, "valley.action.upgrade");
    case "light": return t(locale, "valley.action.light");
    case "make_treat": return t(locale, "valley.action.make_treat");
    case "buy_bed": return t(locale, "valley.action.buy_bed");
    case "play": return t(locale, "valley.action.play");
    default: return t(locale, "kingdom.confirm");
  }
}

export function offerLabel(locale: Locale, { command: cmd }: Offer) {
  switch (cmd.action) {
    case "restore": return t(locale, "valley.action.restore", { what: kingdomItems(locale)[cmd.target] });
    case "plant": return t(locale, "valley.action.plant", { what: cropLabels(locale)[cmd.target] });
    case "harvest": return t(locale, "valley.action.harvest", { what: cropLabels(locale)[cmd.target] });
    case "search": return t(locale, "valley.action.search", { what: kingdomPets(locale)[cmd.target] });
    case "outing": return t(locale, "valley.action.outing", { what: keepsakeLabels(locale)[cmd.choice] });
    case "research": return studyLabels(locale)[cmd.target];
    case "buy_finish":
    case "finish": return finishLabels(locale)[cmd.choice];
    case "buy_toy":
    case "choose_toy": return toyLabels(locale)[cmd.choice];
    case "feed": return cmd.choice === "berries" ? t(locale, "valley.feed.berries") : t(locale, "valley.feed.treat");
    default: return specialOfferLabel(locale, cmd.action);
  }
}

export function turnLabel(locale: Locale, count: number) {
  return count === 1 ? t(locale, "valley.afterOne") : t(locale, "valley.afterMany", { count });
}
