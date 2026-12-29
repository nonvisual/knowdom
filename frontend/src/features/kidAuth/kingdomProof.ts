import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import type { Item, Kingdom, KingdomCommand } from "../../api/kingdom";
import { expect } from "../../shared/browserProof";
import { practiceHome } from "../../shared/practiceSlotsProof";

const catalogue: Kingdom["catalogue"] = [
  { item: "flowers", price: 5, requires: null },
  { item: "banner", price: 10, requires: null },
  { item: "bridge", price: 20, requires: null },
  { item: "garden", price: 20, requires: null },
  { item: "nest", price: 30, requires: null },
  { item: "pond", price: 30, requires: null },
  { item: "treehouse", price: 40, requires: "bridge" },
  { item: "mill", price: 45, requires: "bridge" },
  { item: "sanctuary", price: 55, requires: "nest" },
  { item: "tower", price: 60, requires: null },
  { item: "market", price: 65, requires: null },
  { item: "castle", price: 120, requires: "tower" },
];

export function kingdomSnapshot(balance: number, lessons = 0): Kingdom {
  return { balance, lessons, color: "gold", introduced: false, goal: null, companion: "dragon", owned: [], catalogue };
}

// Synthetic snapshots imitate a saved state across browser reloads. This does
// not prove real writes or ledger arithmetic; service integration owns those.
export async function routeKingdomJourney(page: Page, pricedSite: Item, amount: 0 | 13) {
  const state = kingdomSnapshot(100, 2);
  const kid = randomUUID();
  const writes: string[] = [];
  const purchaseKeys: string[] = [];
  let locked = false;
  let completed = false;
  const ids = Array.from({ length: 12 }, () => randomUUID());
  const mission = {
    mission_id: randomUUID(), source_receipt_id: null, practice_date: "2026-12-15",
    sequence: 1, blocks: [{ topic_id: "A4", exercise_ids: ids }],
  };
  const prompt = {
    exercise_id: ids[11], remaining: 1, phase: 1,
    parameters: { layout: "inline", operation: "addition", operands: [27, 38] },
  };
  const progress = () => completed
    ? { status: "completed", prompt: null, reward: { amount, balance_after: state.balance } }
    : { status: "started", prompt, reward: null };
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({
    json: locked ? { status: "locked", kid_id: null, expires_at: null }
      : { status: "unlocked", kid_id: kid, expires_at: new Date(Date.now() + 300_000).toISOString() },
  }));
  await page.route("**/api/v1/kid/lock", (route) => {
    writes.push("lock");
    locked = true;
    return route.fulfill({ status: 204 });
  });
  await page.route("**/api/v1/kid/practice/home", (route) => {
    const status = completed ? "completed" : "started";
    const home = practiceHome({ mainStatus: status, main: { ...mission, status }, adventures: ["mixed"], sideAward: amount ? 5 : 0 });
    if (!completed) {
      home.main.remaining_exercises = 1;
      home.main.estimated_minutes = 1;
    }
    return route.fulfill({ json: home });
  });
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: state.balance } }));
  await page.route(`**/api/v1/kid/missions/${mission.mission_id}/progress`, (route) => route.fulfill({ json: progress() }));
  await page.route(`**/api/v1/kid/missions/${mission.mission_id}/exercises/${ids[11]}/attempts`, (route) => {
    expect(completed).toBe(false);
    expect(route.request().postDataJSON()).toMatchObject({ answer: "65", phase: 1 });
    writes.push("attempt");
    completed = true;
    state.balance += amount;
    state.lessons++;
    return route.fulfill({ status: 201, json: {
      attempt_id: randomUUID(), exercise_id: ids[11], ordinal: 1, verdict: "correct",
      reveal_answer: null, progress: progress(),
    } });
  });
  await page.route("**/api/v1/kid/kingdom", (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: state });
    expect(route.request().method()).toBe("POST");
    const command: KingdomCommand = route.request().postDataJSON();
    writes.push(`${command.action}:${command.value}`);
    switch (command.action) {
      case "introduce": state.introduced = true; break;
      case "color": state.color = command.value; break;
      case "goal": state.goal = command.value || null; break;
      case "companion": state.companion = command.value; break;
      case "buy": {
        expect(command.value).toBe(pricedSite);
        const key = route.request().headers()["idempotency-key"];
        expect(key).toMatch(/^[a-f\d-]{36}$/);
        purchaseKeys.push(key);
        if (purchaseKeys.length === 2) {
          expect(key).toBe(purchaseKeys[0]);
          break;
        }
        expect(purchaseKeys).toHaveLength(1);
        const site = catalogue.find(({ item }) => item === command.value)!;
        state.balance -= site.price;
        state.owned.push(site.item);
        // Simulate a committed purchase with an unreadable first reply. A
        // second tap uses the same key; the mock does not debit it again.
        if (pricedSite === "garden") return route.fulfill({ json: null });
        break;
      }
    }
    return route.fulfill({ json: state });
  });
  return { writes, purchaseKeys, state };
}
