import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import type { Command, ValleySite } from "../../api/valley";
import { expect } from "../../shared/browserProof";
import { fixtureOffer, fixtureValley, withFixtureOffers } from "../../shared/fixtures/valley";
import { practiceHome } from "../../shared/practiceSlotsProof";

// Synthetic snapshots imitate a saved state across browser reloads. This does
// not prove real writes or ledger arithmetic; service integration owns those.
export async function routeKingdomJourney(page: Page, pricedSite: ValleySite, amount: 0 | 13) {
  const state = fixtureValley(5, 2);
  const kid = randomUUID();
  const expires = new Date(Date.now() + 300_000).toISOString();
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
      : { status: "unlocked", kid_id: kid, expires_at: expires },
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
    state.turn++;
    return route.fulfill({ status: 201, json: {
      attempt_id: randomUUID(), exercise_id: ids[11], ordinal: 1, verdict: "correct",
      reveal_answer: null, progress: progress(),
    } });
  });
  await page.route("**/api/v1/kid/kingdom/valley", (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: withFixtureOffers(state) });
    expect(route.request().method()).toBe("POST");
    const command: Command = route.request().postDataJSON();
    expect(route.request().headers()["x-knowdom-tablet"]).toBe("1");
    const key = route.request().headers()["idempotency-key"];
    expect(key).toMatch(/^[a-f\d-]{36}$/);
    writes.push(`${command.action}:${command.target}`);
    switch (command.action) {
      case "introduce": state.introduced = true; break;
      case "color": state.color = command.target; break;
      case "goal": state.goal = command.target || null; break;
      case "welcome": {
        expect(state.encounters).toContain("dragon");
        expect(command).toMatchObject({ target: "dragon", choice: "spark" });
        state.encounters = [];
        state.wish = state.next_step = null;
        state.offers = [];
        state.companion = "dragon";
        state.beds.dragon = { name: "spark", growth: 0, bed: false, toys: [], toy: null,
          care_cycle: 0, reaction: null, hangout: null, pose: null };
        break;
      }
      case "research": {
        const offer = state.offers.find(({ command: cmd }) => cmd.action === "research" && cmd.target === command.target);
        if (!offer || offer.blocked) throw new Error("Research is unavailable");
        state.study = { target: command.target, due_turn: state.turn + offer.turns };
        state.balance -= offer.price;
        state.forecast = [{ ...state.study, kind: "discovery", site: "lab" }];
        offer.blocked = "project_busy";
        break;
      }
      case "restore": {
        expect(command.target).toBe(pricedSite);
        purchaseKeys.push(key);
        if (purchaseKeys.length === 2) {
          expect(key).toBe(purchaseKeys[0]);
          break;
        }
        expect(purchaseKeys).toHaveLength(1);
        state.balance -= 5;
        state.owned.push(pricedSite);
        const pet = pricedSite === "garden" ? "fox" : "turtle";
        state.offers.push(fixtureOffer({ action: "search", target: pet, choice: "", expected_cycle: 0 },
          { site: pricedSite, price: 3, turns: 1, blocked: "insufficient_embers" }));
        // Simulate a committed purchase with an unreadable first reply. A
        // second tap uses the same key; the mock does not debit it again.
        if (pricedSite === "garden") return route.fulfill({ json: null });
        break;
      }
      default: throw new Error(`Unexpected valley command: ${command.action}`);
    }
    return route.fulfill({ json: withFixtureOffers(state) });
  });
  return { writes, purchaseKeys, state };
}
