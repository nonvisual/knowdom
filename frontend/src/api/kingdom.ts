import { z } from "zod";

import type { components } from "./generated";
import { request, RequestError } from "./onboarding";

type Snapshot = components["schemas"]["KingdomSnapshot"];
type Mutation = components["schemas"]["KingdomMutation"];
const item = z.enum(["flowers", "banner", "bridge", "garden", "nest", "pond",
  "treehouse", "mill", "sanctuary", "tower", "market", "castle"] satisfies Snapshot["owned"]);
const color = z.enum(["gold", "berry", "ocean", "forest", "violet", "sunset"] satisfies Snapshot["color"][]);
const companion = z.enum(["dragon", "fox", "owl", "turtle"] satisfies Snapshot["companion"][]);
const nonnegative = z.int().nonnegative();
const catalogueEntry = z.object({ item, price: z.int().positive(), requires: item.nullable() });
const kingdom = z.object({
  balance: nonnegative, lessons: nonnegative, color, introduced: z.boolean(),
  goal: item.nullable(), companion, owned: z.array(item), catalogue: z.array(catalogueEntry),
}).refine(({ goal, owned, catalogue }) => {
  const sites = new Set(catalogue.map((entry) => entry.item));
  return sites.size === catalogue.length && new Set(owned).size === owned.length
    && owned.every((site) => sites.has(site)) && (!goal || sites.has(goal))
    && catalogue.every(({ requires }) => !requires || sites.has(requires));
});

export type Kingdom = z.infer<typeof kingdom>;
export type Item = z.infer<typeof item>;
export type KingdomColor = z.infer<typeof color>;
export type Companion = z.infer<typeof companion>;
export type KingdomCommand =
  | { action: "buy"; value: Item }
  | { action: "goal"; value: Item | "" }
  | { action: "color"; value: KingdomColor }
  | { action: "companion"; value: Companion }
  | { action: "introduce"; value: "" };

const path = "/api/v1/kid/kingdom";
const pendingBuyPrefix = "knowdom.pendingKingdomBuy.";

export async function readKingdom(signal: AbortSignal): Promise<Kingdom> {
  return kingdom.parse(await request(path, { signal })) satisfies Snapshot;
}

export function clearPendingKingdomBuy() {
  for (const site of item.options) sessionStorage.removeItem(pendingBuyPrefix + site);
}

export async function changeKingdom(command: KingdomCommand): Promise<Kingdom> {
  const storage = command.action === "buy" ? pendingBuyPrefix + command.value : undefined;
  const headers: Record<string, string> = { "Content-Type": "application/json", "X-Knowdom-Tablet": "1" };
  if (storage) {
    const saved = z.uuid().safeParse(sessionStorage.getItem(storage));
    const key = saved.success ? saved.data : crypto.randomUUID();
    sessionStorage.setItem(storage, key);
    headers["Idempotency-Key"] = key;
  }
  function clearRequest() {
    if (storage && sessionStorage.getItem(storage) === headers["Idempotency-Key"]) {
      sessionStorage.removeItem(storage);
    }
  }
  try {
    const result = kingdom.parse(await request(path, {
      method: "POST", headers, body: JSON.stringify(command satisfies Mutation),
    })) satisfies Snapshot;
    clearRequest();
    return result;
  } catch (error) {
    if (error instanceof RequestError && error.status >= 400 && error.status < 500) clearRequest();
    throw error;
  }
}
