import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";

import { fixtureOffer, fixtureValley, withFixtureOffers } from "../../shared/fixtures/valley";
import { t } from "../../shared/i18n/messages";
import { forestSites } from "../../shared/valleyPlan";
import type { Valley, ValleySite } from "../../shared/valleySchema";
import { KingdomScene } from "./KingdomScene";
import { SitePreview } from "./SitePreview";

function views(site: ValleySite, valley: Valley) {
  const map = renderToStaticMarkup(<KingdomScene kingdom={valley} forest={forestSites.includes(site)}
    preview={site} light="sun" locale="en" onSelect={vi.fn()} />);
  const detail = renderToStaticMarkup(<SitePreview site={site} valley={valley} locale="en"
    busy={false} saving={false} saveError={false} close={vi.fn()} act={vi.fn()} select={vi.fn()} />);
  return { map, detail };
}

test.each([
  ["castle", "castle-before"], ["garden", "garden-before"], ["hollow_oak", "treehouse-before"],
  ["echo_post", "tower-before"], ["nursery", "garden-before"], ["moss_bed", "empty"], ["crossing", "scaffold-1"],
] satisfies [ValleySite, string][])("inspecting %s keeps the same unrestored art in both views", (site, file) => {
  const valley = withFixtureOffers({ ...fixtureValley(20), completed: { survey: 1 } });
  for (const html of Object.values(views(site, valley))) {
    expect(html).toContain(`${file}.webp`);
    expect(html).not.toContain(`${site}-after.webp`);
    expect(html).not.toContain('data-stage="1"');
  }
});

test("the sheet and map both show the current scaffold during construction", () => {
  const valley: Valley = { ...fixtureValley(0, 5), construction: { target: "crossing", due_turn: 7 } };
  for (const html of Object.values(views("crossing", valley))) {
    expect(html).toContain("scaffold-2.webp");
    expect(html).not.toContain("scaffold-1.webp");
  }
});

test.each([
  [false, false, "nest-before"], [false, true, "nest-before"],
  [true, false, "nest-after"], [true, true, "egg-nest-after"],
] satisfies [boolean, boolean, string][])("nest owned %s, dragon encounter %s", (owned, encounter, file) => {
  const valley: Valley = { ...fixtureValley(5), owned: owned ? ["nest"] : [], encounters: encounter ? ["dragon"] : [] };
  for (const html of Object.values(views("nest", valley))) {
    expect(html).toContain(`${file}.webp`);
    expect(html.includes("egg-nest")).toBe(owned && encounter);
  }
});

test("the banner remains for sale and shows the saved colour without a second pennant", () => {
  const valley = withFixtureOffers(fixtureValley(5));
  const { map, detail } = views("banner", valley);
  expect(map).not.toContain("kingdom-royal-pennant");
  expect(map).toContain("kingdom-map-banner");
  expect(detail).toContain("kingdom-confirm");
  for (const html of Object.values(views("banner", { ...valley, color: "forest", owned: ["banner"] }))) {
    expect(html).toContain('data-banner="forest"');
    expect(html).toContain("banner-after.webp");
  }
});

test.each(["first", "second"] as const)("a fresh render uses the saved %s panorama independently of the castle shape", (panorama) => {
  const valley: Valley = { ...fixtureValley(0), owned: ["castle"], designs: { castle: "second", panorama },
    styles: { castle: { level: 2, finish: "grove", finishes: ["original", "grove"] } } };
  for (const html of Object.values(views("castle", valley))) {
    expect(html).toContain(`data-panorama="${panorama}"`);
    expect(html).toContain("point-castle-2.webp");
    expect(html).toContain('data-finish="grove"');
  }
});

test("the finish picker needs an alternative and shows the cost before preview", () => {
  const original = fixtureOffer({ action: "finish", target: "garden", choice: "original", expected_cycle: null });
  const grove = fixtureOffer({ action: "buy_finish", target: "garden", choice: "grove", expected_cycle: null },
    { price: 2, requires_sites: ["garden", "workshop"] });
  const valley: Valley = { ...fixtureValley(5), owned: ["garden"], offers: [original, { ...grove, blocked: "item_locked" }] };
  expect(views("garden", valley).detail).not.toContain("valley-finish-preview-");
  const { detail } = views("garden", { ...valley, owned: ["garden", "workshop"], offers: [original, grove] });
  expect(detail).toContain("valley-finish-preview-original");
  expect(detail).toContain("valley-finish-preview-grove");
  expect(detail).toContain(t("en", "kingdom.embers", { amount: 2 }));
});
