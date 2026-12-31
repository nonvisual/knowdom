import { z } from "zod";

const count = z.int().nonnegative();
const sites = [
  "flowers", "banner", "bridge", "garden", "nest", "pond", "treehouse", "mill", "sanctuary", "tower",
  "market", "castle", "ranger_lodge", "lab", "workshop",
] as const;
const site = z.enum(sites);
const pet = z.enum(["dragon", "fox", "owl", "turtle"]);
const color = z.enum(["gold", "berry", "ocean", "forest", "violet", "sunset"]);
const crop = z.enum(["berries", "luminous"]);
const discovery = z.enum(["luminous_plants", "invention"]);
const keepsake = z.enum(["leaf", "shell", "feather", "scale"]);
const name = z.enum(["pip", "moss", "clover", "spark"]);
const finish = z.enum(["original", "grove", "starlight"]);
const toy = z.enum(["ball", "kite", "enchanted"]);
const food = z.enum(["berries", "treat"]);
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
  command("plant", crop, empty, true), command("harvest", crop, empty, true),
  command("research", discovery, empty, true), command("search", pet, empty, true),
  command("outing", pet, keepsake, true), command("collect", pet, empty, true),
  command("welcome", pet, name, false), command("companion", pet, empty, false),
  command("upgrade", site, empty, false), command("buy_finish", site, finish, false),
  command("finish", site, finish, false), command("light", z.literal("garden"), empty, false),
  command("make_treat", z.literal("treat"), empty, true), command("buy_bed", pet, empty, false),
  command("buy_toy", pet, toy, false), command("choose_toy", pet, toy, false),
  command("feed", pet, food, true), command("play", pet, empty, true),
]);

const offer = z.object({
  command: commandSchema, site: site.nullable(), price: count, turns: count,
  requires_sites: z.array(site), requires_discovery: discovery.nullable(), blocked: blocked.nullable(),
});
const bedroom = z.object({
  name: name.nullable(), growth: count.max(25), bed: z.boolean(), toys: z.array(toy), toy: toy.nullable(),
  care_cycle: count, reaction: z.enum(["fed", "played"]).nullable(),
});
const style = z.object({ level: z.union([z.literal(1), z.literal(2)]), finishes: z.array(finish), finish });
const due = { due_turn: count };
const forecast = z.discriminatedUnion("kind", [
  z.object({ ...due, site: z.literal("garden"), kind: z.literal("harvest"), target: crop }),
  z.object({ ...due, site: z.literal("lab"), kind: z.literal("discovery"), target: discovery }),
  z.object({ ...due, site, kind: z.literal("encounter"), target: pet }),
  z.object({ ...due, site: z.literal("ranger_lodge"), kind: z.literal("keepsake"), target: keepsake }),
]);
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
