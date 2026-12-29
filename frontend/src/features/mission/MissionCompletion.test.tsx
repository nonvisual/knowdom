import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";

import type { MissionProgress } from "../../api/numericMission";
import { t, type Locale } from "../../shared/i18n/messages";
import { MissionCompletion } from "./MissionCompletion";

function render(locale: Locale, reward: MissionProgress["reward"], slot: "main" | "side" = "main") {
  return renderToStaticMarkup(<MissionCompletion locale={locale} slot={slot} reward={reward} celebrate={false}
    count={null} onHome={vi.fn()} extraChoice={null} />);
}

test.each(["de", "en"] as const)("shows the committed bonus and its reason on reload in %s", (locale) => {
  const improved = render(locale, { amount: 13, balance_after: 113, bonus: "improved", bonus_amount: 3 });
  expect(improved).toContain(t(locale, "runner.bonusImproved"));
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
