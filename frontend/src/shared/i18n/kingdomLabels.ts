import { t, type Locale } from "./messages";

export function kingdomItems(locale: Locale) {
  return {
    flowers: t(locale, "kingdom.item.flowers"), banner: t(locale, "kingdom.item.banner"),
    bridge: t(locale, "kingdom.item.bridge"), garden: t(locale, "kingdom.item.garden"),
    nest: t(locale, "kingdom.item.nest"), pond: t(locale, "kingdom.item.pond"),
    treehouse: t(locale, "kingdom.item.treehouse"), mill: t(locale, "kingdom.item.mill"),
    sanctuary: t(locale, "kingdom.item.sanctuary"), tower: t(locale, "kingdom.item.tower"),
    market: t(locale, "kingdom.item.market"), castle: t(locale, "kingdom.item.castle"),
    ranger_lodge: t(locale, "valley.site.ranger_lodge"),
    lab: t(locale, "valley.site.lab"), workshop: t(locale, "valley.site.workshop"),
  };
}

export function kingdomPets(locale: Locale) {
  return {
    dragon: t(locale, "kingdom.pet.dragon"), fox: t(locale, "kingdom.pet.fox"),
    owl: t(locale, "kingdom.pet.owl"), turtle: t(locale, "kingdom.pet.turtle"),
  };
}
