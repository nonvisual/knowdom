import { bookText, campaignLabel, type CampaignKey } from "../../shared/i18n/campaign";
import type { CampaignId, Crop, Discovery, Pet, Valley, ValleySite } from "../../shared/valleySchema";
import { SiteLink, type ValleyContext } from "./ValleyActions";

export const valleyPlaces: ValleySite[] = [
  "garden", "nest", "pond", "ranger_lodge", "lab", "workshop", "flowers", "banner",
  "bridge", "mill", "treehouse", "sanctuary", "market", "tower", "castle",
];
export const forestPlaces: ValleySite[] = ["hollow_oak", "moss_bed", "nursery", "echo_post", "crossing"];
export const places = [...valleyPlaces, ...forestPlaces];
export const pets: Pet[] = ["fox", "dragon", "turtle", "owl", "otter", "hare", "bat"];
export const seeds: Crop[] = ["berries", "luminous", "petal", "pumpkin", "lily", "pea", "moth", "bell", "striped", "nightbell"];
export const studies: Discovery[] = [
  "luminous_plants", "invention", "soil", "pigments", "warmth", "waterproofing", "lenses", "wind",
  "weaving", "aurora", "tree_rings", "grafting", "clockwork", "resonance", "night_bloom", "balance",
];
export const journeys: CampaignId[] = [
  "dusk", "island", "stars", "meadow", "survey", "moss_bank", "stump", "trail", "echo", "ravine", "far_bank", "backdrop", "sample",
];
export type Festival = keyof NonNullable<Valley["souvenirs"]>;
export const festivals: Festival[] = ["picnic", "lanterns", "parade", "theatre"];
export const isFestival = (id: CampaignId): id is Festival => festivals.some(key => key === id);
export const souvenirs = {
  picnic: "keepsakes", lanterns: "arch", parade: "portrait", theatre: "screen",
} as const satisfies Record<Festival, CampaignKey>;
export const scenes: CampaignId[] = ["puppet_stage", "houseboat", "sky_garden", "village", "reading_room", "organ", "diorama"];
export const stories: CampaignId[] = ["garden_light", "float_lily", "star_chart", "vine"];
export const plans: CampaignId[] = [
  "bed_two", "bed_three", "seed_house", "boathouse", "boat", "lantern", "telescope", "sky_landing", "glider",
  "den", "burrow", "roost", "keeper", "carver", "figure", "walking_toy", "cart", "cross_seeds", "inspect", "model",
];
export const groups: { title: CampaignKey; ids: CampaignId[] }[] = [
  { title: "friends", ids: pets }, { title: "journeys", ids: journeys }, { title: "stories", ids: stories },
  { title: "growing", ids: seeds }, { title: "studies", ids: studies }, { title: "plans", ids: plans },
  { title: "festivals", ids: festivals }, { title: "scenes", ids: scenes }, { title: "places", ids: places },
];

// Illustrated landmarks, not eligibility rules. The server chooses the actual next offer.
const routes: Partial<Record<CampaignId, CampaignId[]>> = {
  fox: ["garden"], dragon: ["nest"], turtle: ["pond"], owl: ["bridge", "treehouse"],
  otter: ["lab", "invention", "pond", "waterproofing", "boathouse", "ranger_lodge", "boat", "island", "den"],
  hare: ["lab", "invention", "lenses", "ranger_lodge", "wind", "treehouse", "sky_landing", "glider", "meadow", "burrow"],
  bat: ["survey", "hollow_oak", "tree_rings", "echo_post", "clockwork", "trail", "resonance", "echo", "roost"],
  castle: ["tower"], garden_light: ["garden", "lab", "luminous_plants", "luminous", "workshop"],
  island: ["pond", "invention", "waterproofing", "boathouse", "ranger_lodge", "boat"],
  stars: ["lab", "invention", "lenses", "ranger_lodge", "telescope", "tower"],
  meadow: ["lenses", "wind", "treehouse", "sky_landing", "glider"], dusk: ["luminous", "lantern", "mill"],
  survey: ["ranger_lodge"], hollow_oak: ["survey"], nursery: ["hollow_oak", "tree_rings", "grafting"],
  echo_post: ["hollow_oak", "tree_rings"], crossing: ["grafting", "resonance", "balance", "ravine"],
  far_bank: ["crossing"], sample: ["far_bank", "inspect"], model: ["far_bank", "inspect", "sample"],
  striped: ["keeper", "nursery", "berries", "cross_seeds"], bell: ["keeper"], nightbell: ["echo", "night_bloom"],
  lily: ["island"], pea: ["meadow"], moth: ["dusk"], luminous: ["luminous_plants"], pumpkin: ["seed_house"], petal: ["pigments"],
  float_lily: ["island", "lily", "pond"], star_chart: ["stars", "tower"], vine: ["meadow", "pea", "treehouse"],
  lantern: ["luminous", "ranger_lodge"], boat: ["boathouse", "ranger_lodge"], glider: ["sky_landing", "ranger_lodge"],
  den: ["island"], burrow: ["meadow"], roost: ["echo"], stump: ["hollow_oak"], trail: ["echo_post", "clockwork"],
  echo: ["trail", "resonance"], backdrop: ["far_bank"], diorama: ["crossing", "model"],
  figure: ["carver"], walking_toy: ["carver", "clockwork"], cart: ["keeper", "clockwork"],
  ticket_booth: ["crossing"], paint: ["crossing"], crest: ["crossing"], table: ["theatre"], trim: ["theatre"],
  rail_garden: ["ravine"], arrival_bell: ["ravine"], gallery: ["crossing"], tunnel: ["far_bank"], balcony: ["far_bank"],
  cabinet: ["far_bank"], lens_frame: ["inspect"], plinth: ["sample"], shadow_figures: ["backdrop"], wheel: ["trail"],
  chime: ["bell"], stripes: ["striped"], path_light: ["nightbell"], shadow_prop: ["nightbell"], wings: ["moth"],
  swatch: ["petal"], garland: ["petal"], glow_trail: ["luminous"], cloud_roof: ["pea"], roll: ["warmth", "pumpkin"],
};

const landmarks: Partial<Record<CampaignId, ValleySite>> = {
  garden_light: "workshop", float_lily: "pond", star_chart: "tower", vine: "treehouse",
  bed_two: "garden", bed_three: "garden", seed_house: "garden", den: "pond", burrow: "treehouse", roost: "echo_post",
  boathouse: "pond", sky_landing: "treehouse", lantern: "ranger_lodge", telescope: "ranger_lodge",
  cart: "hollow_oak", walking_toy: "hollow_oak", cross_seeds: "nursery", inspect: "hollow_oak", model: "hollow_oak",
};

export function location(valley: Valley, id: CampaignId) {
  const place = places.find(site => site === id);
  if (place) return place;
  if (landmarks[id]) return landmarks[id];
  if (studies.some(study => study === id)) return "lab";
  if (seeds.some(seed => seed === id)) return "garden";
  return valley.offers.find(({ command, site }) => site && command.target === id &&
    ["campaign", "search", "welcome", "collect"].includes(command.action))?.site;
}

export function Route({ id, locale, valley, select }: ValleyContext & { id: CampaignId }) {
  const offer = valley.offers.find(({ command }) => command.target === id &&
    ["campaign", "restore", "research", "plant"].includes(command.action));
  const fallback = [...(offer?.requires_sites ?? []), ...(offer?.requires_discovery ? [offer.requires_discovery] : [])];
  const steps = [...new Set(routes[id] ?? fallback)].filter(step => step !== id);
  if (!steps.length) return null;
  return <details className="campaign-route">
    <summary>{bookText(locale, "route")}</summary>
    <ol>{steps.map(step => {
      const site = location(valley, step);
      return <li key={step}>{site
        ? <SiteLink locale={locale} site={site} select={select}>{campaignLabel(locale, step)}</SiteLink>
        : campaignLabel(locale, step)}</li>;
    })}</ol>
  </details>;
}
