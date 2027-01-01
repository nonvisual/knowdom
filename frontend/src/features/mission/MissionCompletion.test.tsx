import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import type { MissionProgress } from "../../api/numericMission";
import type { Valley } from "../../api/valley";
import { fixtureValley, withFixtureOffers } from "../../shared/fixtures/valley";
import { t, type Locale } from "../../shared/i18n/messages";
import { MissionCompletion, type CompletionArtwork } from "./MissionCompletion";

const artwork: CompletionArtwork = {
  PetArt: ({ pet, growth }) => <span data-pet={pet} data-growth={growth} />,
  SiteArt: ({ item, owned }) => <span data-item={item} data-owned={owned} />,
};

function render(locale: Locale, reward: MissionProgress["reward"], slot: "main" | "side" = "main", kingdom?: Valley,
  beforeTurn?: number, wish: Valley["wish"] = null) {
  return renderToStaticMarkup(<MissionCompletion locale={locale} slot={slot} reward={reward} celebrate={false}
    count={null} onHome={() => {}} onVisitKingdom={() => {}} kingdom={kingdom} artwork={artwork}
    baseline={beforeTurn === undefined ? undefined : { turn: beforeTurn, wish }} />);
}

test.each(["de", "en"] as const)("shows the committed bonus and its reason on reload in %s", (locale) => {
  const improved = render(locale, { amount: 13, balance_after: 113, bonus: "improved", bonus_amount: 3 });
  expect(improved).toContain(t(locale, "runner.bonusImproved"));
  const base = render(locale, { amount: 10, balance_after: 110, bonus: "none", bonus_amount: 0 });
  expect(base).toContain(t(locale, "runner.baseAward"));
  expect(base).not.toContain("mission-ember-bonus");
  const limited = render(locale, { amount: 4, balance_after: 140, bonus: "none", bonus_amount: 0 });
  expect(limited).toContain(t(locale, "runner.limitAward"));
  expect(limited).not.toContain(t(locale, "runner.baseAward"));
  const clipped = render(locale, { amount: 11, balance_after: 140, bonus: "perfect", bonus_amount: 1 });
  expect(clipped).toContain(t(locale, "runner.bonusPerfect"));
  expect(clipped).toContain(t(locale, "runner.bonusIncluded").replace("{amount}", "1"));
});

test("does not infer a bonus for an old grant, a cap, or a side mission", () => {
  expect(render("en", { amount: 13, balance_after: 113 })).not.toContain("mission-ember-bonus");
  expect(render("en", { amount: 0, balance_after: 140, bonus: "none", bonus_amount: 0 }))
    .not.toContain("mission-ember-bonus");
  expect(render("en", { amount: 5, balance_after: 105, bonus: "none", bonus_amount: 0 }, "side"))
    .not.toContain("mission-ember-bonus");
});

test.each(["de", "en"] as const)("keeps exactly two exits when the kingdom and reward are unavailable in %s", (locale) => {
  const result = render(locale, null, "side");
  expect(result.match(/<button\b/g)).toHaveLength(2);
  expect(result.indexOf(t(locale, "runner.finishToday"))).toBeLessThan(result.indexOf(t(locale, "kingdom.open")));
  expect(result).toContain(t(locale, "runner.missingReward"));
  expect(result).not.toContain(t(locale, "runner.reward"));
  expect(result).not.toContain(t(locale, "daily.done"));
  expect(result).not.toContain("kingdom-result-goal");
});

test("shows lesson progress and the chosen goal even at the Ember cap", () => {
  const result = render("en", { amount: 0, balance_after: 140 }, "side", withFixtureOffers({
    ...fixtureValley(150, 10), companion: "owl", introduced: true, goal: "castle",
    beds: { owl: { name: "clover", growth: 3, bed: false, toys: [], toy: null, care_cycle: 3, reaction: "fed", hangout: null, pose: null } },
  }));
  expect(result).toContain(t("en", "practice.capReached"));
  expect(result).toContain("<strong>150</strong>");
  expect(result).toContain("Valley chapter 10");
  expect(result).toContain('data-pet="owl" data-growth="3"');
  expect(result).toContain("Saving for Castle: 18 of 18 Dragon Embers.");
  expect(result).toContain('data-item="castle" data-owned="true"');
  expect(result).not.toContain("numeric-reward");
});

test("the pre-lesson wish wins even after completion clears it; discoveries precede ordinary harvests", () => {
  const valley = {
    ...fixtureValley(8, 3), wish: null, discoveries: { invention: 3 },
    forecast: [{ kind: "harvest", target: "berries", site: "garden", due_turn: 3 }],
  } satisfies Valley;
  expect(render("en", null, "main", valley, 2)).toMatch(/Inventions.*<details>.*Berries to pick/);
  expect(render("en", null, "main", valley, 2, "berries")).toMatch(/Berries to pick.*<details>.*Inventions/);
  const encounter: Valley = { ...valley, forecast: [
    ...valley.forecast, { kind: "encounter", target: "fox", site: "garden", due_turn: 3 },
  ] };
  expect(render("en", null, "main", encounter, 2, "invention")).toMatch(/Inventions.*<details>.*Fox/);
});

test("a fresh result separates a new harvest from an older trip and a study due next", () => {
  const valley = {
    ...fixtureValley(8, 3),
    forecast: [
      { kind: "encounter", target: "turtle", site: "pond", due_turn: 1 },
      { kind: "harvest", target: "berries", site: "garden", due_turn: 3 },
      { kind: "discovery", target: "invention", site: "lab", due_turn: 4 },
    ],
  } satisfies Valley;
  const result = render("en", { amount: 3, balance_after: 8 }, "side", valley, 2);
  expect(result).toMatch(/Finished this lesson.*?Berries to pick.*?Already waiting.*?Turtle.*?After your next lesson.*?Inventions/);
  const resumed = render("en", { amount: 3, balance_after: 8 }, "side", valley);
  expect(resumed).not.toContain("Finished this lesson");
  expect(resumed).toMatch(/Already waiting.*?Turtle.*?Berries to pick/);
});
