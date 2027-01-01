import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";

import { fixtureOffer, fixtureValley } from "../../shared/fixtures/valley";
import { t } from "../../shared/i18n/messages";
import type { Forecast, Valley } from "../../shared/valleySchema";
import { KingdomTown } from "./KingdomTown";
import { SitePreview } from "./SitePreview";

function town(valley: Valley, outcome?: Forecast) {
  return renderToStaticMarkup(<KingdomTown open locale="en" kingdom={valley} outcome={outcome}
    error={false} checking={false} saving={false} saveError={false} act={vi.fn()} leave={vi.fn()}
    retry={vi.fn()} clearSaveError={vi.fn()} />);
}

test("the region switch appears after the survey and a forest result opens one detail on that map", () => {
  const valley = { ...fixtureValley(10), introduced: true };
  expect(town(valley)).not.toContain("region-forest");
  const html = town({ ...valley, completed: { survey: 1 }, owned: ["moss_bed"] },
    { site: "moss_bed", target: "nightbell", kind: "harvest", due_turn: 0 });
  expect(html).toContain('data-testid="region-forest" aria-pressed="true"');
  expect(html).toContain('data-site="moss_bed"');
  expect(html.match(/<dialog\b/g)).toHaveLength(1);
  expect(html).toContain("kingdom-dock-map");
  expect(html).not.toContain('data-testid="kingdom-panel"');
});

test("a meeting result leads with the ranger even when the first bed is ripe", () => {
  const valley: Valley = {
    ...fixtureValley(0, 3), introduced: true, owned: ["garden"], crop: { target: "berries", due_turn: 3 },
    plots: { second: { target: "berries", due_turn: 3 } },
    trip: { target: "fox", due_turn: 3, keepsake: null },
    offers: [
      fixtureOffer({ action: "search", target: "fox", choice: "", expected_cycle: 2 }, { blocked: "project_busy" }),
      fixtureOffer({ action: "collect", target: "fox", choice: "", expected_cycle: 2 }, { site: "garden" }),
      fixtureOffer({ action: "harvest", target: "berries", choice: "second", expected_cycle: 1 }),
      fixtureOffer({ action: "harvest", target: "berries", choice: "", expected_cycle: 2 }),
    ],
  };
  const html = town(valley, { site: "garden", target: "fox", kind: "encounter", due_turn: 3 });
  expect(html).toContain("valley-collect-fox");
  expect(html.indexOf("valley-collect-fox")).toBeLessThan(html.indexOf('data-testid="valley-harvest-berries"'));
  expect(html.match(/data-testid="valley-harvest-berries-second"/g)).toHaveLength(1);
});

test.each(["de", "en"] as const)("a named otter opens directly with saved choices and only available snacks in %s", (locale) => {
  const valley: Valley = {
    ...fixtureValley(7), owned: ["pond", "garden"],
    beds: { otter: { growth: 10, name: "pip", bed: false, toys: ["mobile"], toy: "mobile", pose: "first",
      hangout: "garden", care_cycle: 8, reaction: null } },
    offers: [
      fixtureOffer({ action: "pose", target: "otter", choice: "first", expected_cycle: null }),
      fixtureOffer({ action: "hangout", target: "otter", choice: "garden", expected_cycle: null }),
      fixtureOffer({ action: "feed", target: "otter", choice: "roll", expected_cycle: 8 }),
      fixtureOffer({ action: "feed", target: "otter", choice: "pumpkin", expected_cycle: 8 }, { blocked: "supplies_missing" }),
      fixtureOffer({ action: "harvest", target: "berries", choice: "third", expected_cycle: 1 }),
    ],
  };
  const html = renderToStaticMarkup(<SitePreview site="pond" pet="otter" valley={valley} locale={locale}
    busy={false} saving={false} saveError={false} close={vi.fn()} act={vi.fn()} select={vi.fn()} />);
  expect(html).toContain(t(locale, "valley.name.pip"));
  expect(html).toContain(t(locale, "valley.feed.roll"));
  expect(html).not.toContain("valley-feed-otter-pumpkin");
  expect(html).toContain("valley-pick-feed-otter");
  expect(html).toContain('data-testid="valley-pose-otter-first" aria-pressed="true"');
  expect(html).toContain('data-testid="valley-hangout-otter-garden" aria-pressed="true"');
  expect(html).not.toContain("valley-style-preview");
});
