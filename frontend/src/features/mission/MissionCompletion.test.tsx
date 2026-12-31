import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

import type { Kingdom } from "../../api/kingdom";
import type { MissionProgress } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { MissionCompletion, type CompletionArtwork } from "./MissionCompletion";

const artwork: CompletionArtwork = {
  PetArt: ({ pet, lessons }) => <span data-pet={pet} data-lessons={lessons} />,
  SiteArt: ({ item, owned }) => <span data-item={item} data-owned={owned} />,
};

function render(locale: Locale, reward: MissionProgress["reward"], slot: "main" | "side" = "main", kingdom?: Kingdom) {
  return renderToStaticMarkup(<MissionCompletion locale={locale} slot={slot} reward={reward} celebrate={false}
    count={null} onHome={() => {}} onVisitKingdom={() => {}} kingdom={kingdom} artwork={artwork} />);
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
  const result = render("en", { amount: 0, balance_after: 140 }, "side", {
    balance: 150, lessons: 10, color: "gold", companion: "owl", introduced: true, goal: "castle", owned: [],
    catalogue: [{ item: "castle", price: 120, requires: null }],
  });
  expect(result).toContain(t("en", "practice.capReached"));
  expect(result).toContain("<strong>150</strong>");
  expect(result).toContain("Lessons finished: 10");
  expect(result).toContain('data-pet="dragon" data-lessons="10"');
  expect(result).toContain("Saving for Castle: 120 of 120 Dragon Embers.");
  expect(result).toContain('data-item="castle" data-owned="true"');
  expect(result).not.toContain("numeric-reward");
});
