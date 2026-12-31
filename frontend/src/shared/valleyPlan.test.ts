import { expect, test } from "vitest";

import { fixtureOffer, fixtureValley } from "./fixtures/valley";
import { nextTurn, resultOutcomes, suggestedOffer } from "./valleyPlan";
import { snapshot, type Valley } from "./valleySchema";

test("a lesson at the cap can ripen a crop and finish a search while the study keeps working", () => {
  const before = {
    ...fixtureValley(40, 4), forecast: [
      { kind: "harvest", site: "garden", target: "berries", due_turn: 5 },
      { kind: "encounter", site: "pond", target: "turtle", due_turn: 5 },
      { kind: "discovery", site: "lab", target: "luminous_plants", due_turn: 6 },
    ],
  } satisfies Valley;
  expect(nextTurn(before).map(({ kind }) => kind)).toEqual(["harvest", "encounter"]);
  const after = { ...before, turn: 5 };
  expect(resultOutcomes(after, before.turn)).toEqual({
    completed: before.forecast.slice(0, 2), next: before.forecast.slice(2), waiting: [], unlocked: [],
  });
  const delayed = { ...after, turn: 6, forecast: after.forecast.slice(0, 2), discoveries: { luminous_plants: 6 } };
  expect(resultOutcomes(delayed, 5)).toEqual({
    completed: [before.forecast[2]], next: [], waiting: before.forecast.slice(0, 2), unlocked: [],
  });
  expect(resultOutcomes(delayed, 4)).toEqual({
    completed: [], next: [], waiting: before.forecast.slice(0, 2), unlocked: [before.forecast[2]],
  });
});

test("a free renewable offer stays useful with no balance or unfinished buildings", () => {
  const plant = fixtureOffer({ action: "plant", target: "berries", choice: "", expected_cycle: 12 }, { site: "garden", turns: 1 });
  const outing = fixtureOffer(
    { action: "outing", target: "fox", choice: "leaf", expected_cycle: 0 }, { site: "ranger_lodge", price: 2, blocked: "insufficient_embers" },
  );
  expect(suggestedOffer({ ...fixtureValley(0, 40), offers: [outing, plant] })).toBe(plant);
  expect(suggestedOffer({ ...fixtureValley(0, 40), offers: [outing] })).toBeUndefined();
});

test("validates the action-specific IDs and requires an exact cycle for timed actions", () => {
  const base = fixtureValley(5);
  const valid = fixtureOffer({ action: "research", target: "invention", choice: "", expected_cycle: 0 }, { site: "lab" });
  expect(snapshot.safeParse({ ...base, offers: [valid] }).success).toBe(true);
  expect(snapshot.safeParse({ ...base, offers: [{ ...valid, command: { ...valid.command, expected_cycle: null } }] }).success).toBe(false);
  expect(snapshot.safeParse({ ...base, offers: [{ ...valid, command: { ...valid.command, target: "owl" } }] }).success).toBe(false);
  expect(snapshot.safeParse({ ...base, beds: { dragon: { name: "child entered free text" } } }).success).toBe(false);
});
