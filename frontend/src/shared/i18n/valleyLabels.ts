import type { Forecast, Offer } from "../valleySchema";
import { campaignLabel } from "./campaign";
import { kingdomItems, kingdomPets } from "./kingdomLabels";
import { t, type Locale } from "./messages";

export function cropLabels(locale: Locale) {
  return {
    berries: t(locale, "valley.crop.berries"), luminous: t(locale, "valley.crop.luminous"),
    petal: campaignLabel(locale, "petal"), pumpkin: campaignLabel(locale, "pumpkin"),
    lily: campaignLabel(locale, "lily"), pea: campaignLabel(locale, "pea"),
    moth: campaignLabel(locale, "moth"), bell: campaignLabel(locale, "bell"),
    striped: campaignLabel(locale, "striped"), nightbell: campaignLabel(locale, "nightbell"),
  };
}

export function studyLabels(locale: Locale) {
  return {
    luminous_plants: t(locale, "valley.study.luminous_plants"), invention: t(locale, "valley.study.invention"),
    soil: campaignLabel(locale, "soil"), pigments: campaignLabel(locale, "pigments"),
    warmth: campaignLabel(locale, "warmth"), lenses: campaignLabel(locale, "lenses"),
    waterproofing: campaignLabel(locale, "waterproofing"), weaving: campaignLabel(locale, "weaving"),
    wind: campaignLabel(locale, "wind"), aurora: campaignLabel(locale, "aurora"),
    tree_rings: campaignLabel(locale, "tree_rings"), grafting: campaignLabel(locale, "grafting"),
    clockwork: campaignLabel(locale, "clockwork"), resonance: campaignLabel(locale, "resonance"),
    night_bloom: campaignLabel(locale, "night_bloom"), balance: campaignLabel(locale, "balance"),
  };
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
    blue: t(locale, "valley.finish.blue"), coral: t(locale, "valley.finish.coral"),
    striped: t(locale, "valley.finish.striped"), night: t(locale, "valley.finish.night"),
  };
}

export function toyLabels(locale: Locale) {
  return {
    ball: t(locale, "valley.toy.ball"), kite: t(locale, "valley.toy.kite"), enchanted: t(locale, "valley.toy.enchanted"),
    mobile: t(locale, "valley.toy.mobile"), ribbon: t(locale, "valley.toy.ribbon"),
  };
}

export function outcomeLabel(locale: Locale, row: Forecast) {
  switch (row.kind) {
    case "expedition":
    case "construction": return campaignLabel(locale, row.target);
    case "harvest": return t(locale, "valley.outcome.harvest", { what: cropLabels(locale)[row.target] });
    case "discovery": return studyLabels(locale)[row.target];
    case "encounter": return row.target === "dragon" ? t(locale, "valley.eggReturn")
      : t(locale, "valley.outcome.encounter", { what: kingdomPets(locale)[row.target] });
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

export function offerLabel(locale: Locale, { command: cmd, site }: Offer) {
  if (cmd.action === "search" && cmd.target === "dragon") return t(locale, "valley.findEgg");
  if (cmd.action === "collect" && cmd.target === "dragon" && site === "nest") return t(locale, "valley.placeEgg");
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
    case "feed": return {
      berries: t(locale, "valley.feed.berries"), treat: t(locale, "valley.feed.treat"),
      pumpkin: t(locale, "valley.feed.pumpkin"), roll: t(locale, "valley.feed.roll"), striped: t(locale, "valley.feed.striped"),
    }[cmd.choice];
    case "hangout": return kingdomItems(locale)[cmd.choice];
    case "pose": return cmd.choice === "first" ? t(locale, "valley.pose.first") : t(locale, "valley.pose.second");
    case "wish":
    case "campaign": return campaignLabel(locale, cmd.target);
    case "shape": return kingdomItems(locale)[cmd.target];
    default: return specialOfferLabel(locale, cmd.action);
  }
}

export function turnLabel(locale: Locale, count: number) {
  return count === 1 ? t(locale, "valley.afterOne") : t(locale, "valley.afterMany", { count });
}
