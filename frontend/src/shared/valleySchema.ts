import { z } from "zod";

const count = z.int().nonnegative();
const sites = [
  "flowers", "banner", "bridge", "garden", "nest", "pond", "treehouse", "mill", "sanctuary", "tower",
  "market", "castle", "ranger_lodge", "lab", "workshop",
  "hollow_oak", "moss_bed", "nursery", "echo_post", "crossing",
] as const;
const site = z.enum(sites);
const pet = z.enum(["dragon", "fox", "owl", "turtle", "otter", "hare", "bat"]);
const color = z.enum(["gold", "berry", "ocean", "forest", "violet", "sunset"]);
const crop = z.enum(["berries", "luminous", "petal", "pumpkin", "lily", "pea", "moth", "bell", "striped", "nightbell"]);
const discovery = z.enum([
  "luminous_plants", "invention", "soil", "pigments", "warmth", "lenses", "waterproofing", "weaving", "wind",
  "aurora", "tree_rings", "grafting", "clockwork", "resonance", "night_bloom", "balance",
]);
export const campaignIds = [
  ...sites, ...pet.options, ...crop.options, ...discovery.options, "clear", "garden_light",
  "dusk", "island", "stars", "meadow", "survey", "moss_bank", "stump", "trail", "echo", "ravine", "far_bank",
  "backdrop", "sample", "picnic", "lanterns", "parade", "theatre", "bed_two", "bed_three", "seed_house",
  "boathouse", "sky_landing", "lantern", "boat", "telescope", "glider", "den", "burrow", "roost",
  "float_lily", "star_chart", "vine", "keeper", "carver", "figure", "walking_toy", "cart", "inspect", "model",
  "puppet_stage", "houseboat", "sky_garden", "village", "reading_room", "organ", "diorama",
  "cushion", "roof_garden", "trellis", "sign", "wheel", "marker", "motif", "rail_garden", "arrival_bell",
  "ticket_booth", "paint", "crest", "lookout", "seat", "gallery", "tunnel", "balcony", "shadow_figures",
  "table", "trim", "cabinet", "lens_frame", "plinth", "chime", "stripes", "path_light", "wings", "swatch",
  "roll", "double_treat", "pick_all", "replant", "cross_seeds", "picture", "shared_picnic", "bouquet",
  "panorama", "palette", "glow_trail", "garland", "cloud_roof", "shadow_prop",
] as const;
const campaignId = z.enum(campaignIds);
const campaignChoice = z.enum([
  "", "collect", "railway", "wildlife", "meadow", "table", "river", "courtyard", "pet", "resident", "animal",
  "shadow", "first", "second", "shelf", "garden", "leaf", "moon", "star", "blue", "coral", "northern", "firefly",
  ...sites, ...crop.options, ...color.options, ...pet.options, "keeper", "carver",
]);
const plot = z.enum(["second", "third", "moss"]);
const keepsake = z.enum(["leaf", "shell", "feather", "scale"]);
const name = z.enum(["pip", "moss", "clover", "spark"]);
const finish = z.enum(["original", "grove", "starlight", "blue", "coral", "striped", "night"]);
const toy = z.enum(["ball", "kite", "enchanted", "ribbon", "mobile"]);
const food = z.enum(["berries", "treat", "pumpkin", "roll", "striped"]);
const empty = z.literal("");
const blocked = z.enum([
  "item_locked", "companion_locked", "insufficient_embers", "already_owned",
  "project_busy", "project_not_ready", "research_required", "supplies_missing",
]);

function command<A extends string, T extends z.ZodType<string>, C extends z.ZodType<string>>(
  action: A, target: T, choice: C, cycle: boolean,
) {
  return z.strictObject({
    action: z.literal(action), target, choice, expected_cycle: cycle ? count : z.null(),
  });
}

export const commandSchema = z.discriminatedUnion("action", [
  command("restore", site, empty, false), command("goal", site.or(empty), empty, false),
  command("color", color, empty, false), command("introduce", empty, empty, false),
  command("plant", crop, plot.or(empty), true), command("harvest", crop, plot.or(empty), true),
  command("research", discovery, empty, true), command("search", pet, empty, true),
  command("outing", pet, keepsake, true), command("collect", pet, empty, true),
  command("welcome", pet, name, false), command("companion", pet, empty, false),
  command("upgrade", site, z.enum(["", "third"]), false), command("buy_finish", site, finish, false),
  command("finish", site, finish, false), command("light", z.literal("garden"), empty, false),
  command("make_treat", z.literal("treat"), empty, true), command("buy_bed", pet, empty, false),
  command("buy_toy", pet, toy, false), command("choose_toy", pet, toy, false),
  command("feed", pet, food, true), command("play", pet, empty, true),
  command("campaign", campaignId, campaignChoice, true), command("wish", campaignId, empty, false),
  command("shape", site, z.enum(["first", "second"]), false),
  command("hangout", pet, site, false), command("pose", pet, z.enum(["first", "second"]), false),
]);

const offer = z.object({
  command: commandSchema, site: site.nullable(), price: count, turns: count,
  requires_sites: z.array(site), requires_discovery: discovery.nullable(), blocked: blocked.nullable(),
});
const bedroom = z.object({
  name: name.nullable(), growth: count.max(25), bed: z.boolean(), toys: z.array(toy), toy: toy.nullable(),
  care_cycle: count, reaction: z.enum(["fed", "played"]).nullable(),
  hangout: site.nullable(), pose: z.enum(["first", "second"]).nullable(),
});
const style = z.object({
  level: z.union([z.literal(1), z.literal(2), z.literal(3)]), finishes: z.array(finish), finish,
});
const due = { due_turn: count };
const forecast = z.discriminatedUnion("kind", [
  z.object({ ...due, site: z.enum(["garden", "moss_bed"]), kind: z.literal("harvest"), target: crop }),
  z.object({ ...due, site: z.literal("lab"), kind: z.literal("discovery"), target: discovery }),
  z.object({ ...due, site, kind: z.literal("encounter"), target: pet }),
  z.object({ ...due, site: z.literal("ranger_lodge"), kind: z.literal("keepsake"), target: keepsake }),
  z.object({ ...due, site, kind: z.literal("expedition"), target: campaignId }),
  z.object({ ...due, site, kind: z.literal("construction"), target: campaignId }),
]);
const project = z.object({ ...due, target: campaignId }).nullable();
export const snapshot = z.object({
  balance: count, turn: count, color, introduced: z.boolean(), goal: site.nullable(), companion: pet.nullable(),
  owned: z.array(site), offers: z.array(offer), forecast: z.array(forecast),
  beds: z.partialRecord(pet, bedroom), encounters: z.array(pet), styles: z.partialRecord(site, style),
  crop: z.object({ ...due, target: crop }).nullable(), garden_cycle: count, berries: count, luminous: count,
  treats: count, kitchen_cycle: count, garden_light: z.boolean(),
  study: z.object({ ...due, target: discovery }).nullable(), research_cycle: count,
  discoveries: z.partialRecord(discovery, count),
  trip: z.object({ ...due, target: pet, keepsake: keepsake.nullable() }).nullable(), ranger_cycle: count,
  keepsakes: z.partialRecord(pet, z.object({ kind: keepsake, count })),
  campaign_cycle: count, used_sites: z.array(site),
  completed: z.partialRecord(campaignId, count), designs: z.partialRecord(campaignId, campaignChoice),
  arrangements: z.partialRecord(campaignId, z.array(campaignChoice)),
  souvenirs: z.partialRecord(z.enum(["picnic", "lanterns", "parade", "theatre"]), site).optional(),
  pictures: z.record(z.string().regex(/^[1-9]\d*$/), z.object({ site: site.nullable(), color: color.nullable() })).optional(),
  supplies: z.partialRecord(crop, count), harvested: z.array(crop), rolls: count,
  plots: z.partialRecord(plot, z.object({ ...due, target: crop })),
  expedition: project, construction: project, wish: campaignId.nullable(), next_step: offer.nullable(),
  staging: campaignChoice.nullable(),
});

export type Valley = z.infer<typeof snapshot>;
export type Command = z.infer<typeof commandSchema>;
export type Offer = z.infer<typeof offer>;
export type Forecast = z.infer<typeof forecast>;
export type ValleySite = z.infer<typeof site>;
export type Pet = z.infer<typeof pet>;
export type Color = z.infer<typeof color>;
export type Finish = z.infer<typeof finish>;
export type Toy = z.infer<typeof toy>;
export type PetName = z.infer<typeof name>;
export type CampaignId = z.infer<typeof campaignId>;
export type Crop = z.infer<typeof crop>;
export type Discovery = z.infer<typeof discovery>;
