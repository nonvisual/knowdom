import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";

import { fixtureOffer, fixtureValley } from "../../shared/fixtures/valley";
import { campaignLabel } from "../../shared/i18n/campaign";
import { campaignHint } from "../../shared/i18n/campaignHints";
import { campaignIds, type Valley } from "../../shared/valleySchema";
import { CampaignBook, CampaignNews, CampaignPlace } from "./Campaign";
import type { ValleyContext } from "./ValleyActions";

function context(fields: Partial<Valley>): ValleyContext {
  return { locale: "en", valley: { ...fixtureValley(20, 6), ...fields }, busy: false, act: vi.fn(), select: vi.fn() };
}

test("the book has a child-facing name for every campaign id in both languages", () => {
  for (const id of campaignIds) {
    expect(campaignLabel("de", id)).toMatch(/\S/);
    expect(campaignLabel("en", id)).toMatch(/\S/);
  }
});

test("the book opens on illustrated categories and keeps placement and picture choices out of dropdowns", () => {
  const props = context({ harvested: ["berries", "luminous"], offers: [
    fixtureOffer({ action: "campaign", target: "picture", choice: "tower", expected_cycle: 2 }),
  ] });
  for (const locale of ["de", "en"] as const) {
    const book = renderToStaticMarkup(<CampaignBook {...props} locale={locale} />);
    expect(book).toContain("campaign-category-friends");
    expect(book).toContain("campaign-category-festivals");
    expect(book).toContain("campaign-category-scenes");
    expect(book).toContain('data-id="diorama"');
    expect(book).toContain("campaign-placement-picture-tower");
    expect(book).not.toContain("<select");
  }
});

test("the otter picture keeps the first missing study in focus, including the actual price and balance", () => {
  const step = fixtureOffer({ action: "research", target: "waterproofing", choice: "", expected_cycle: 3 },
    { site: "lab", price: 4, turns: 2 });
  const props = context({ wish: "otter", next_step: step, offers: [step] });
  const book = renderToStaticMarkup(<CampaignBook {...props} />);
  expect(book).toContain("Otter");
  expect(book).toContain("valley-research-waterproofing");
  expect(book).toContain("16 ");
  expect(book).not.toContain("valley-campaign-den");
  const welcome = fixtureOffer({ action: "welcome", target: "otter", choice: "pip", expected_cycle: 4 });
  for (const locale of ["en", "de"] as const) {
    const hint = campaignHint(locale, "otter");
    expect(renderToStaticMarkup(<CampaignBook {...props} locale={locale} />)).not.toContain(hint);
    const ready = context({ wish: "otter", next_step: welcome, offers: [welcome] });
    expect(renderToStaticMarkup(<CampaignBook {...ready} locale={locale} />)).toContain(hint);
  }
  expect(renderToStaticMarkup(<CampaignNews {...props} />)).toContain("Waterproofing");
});

test("independent beds preserve the offer choice and leave original first-bed controls to Garden", () => {
  const props = context({
    owned: ["garden"], plots: { second: { target: "berries", due_turn: 5 } },
    offers: [
      fixtureOffer({ action: "plant", target: "berries", choice: "", expected_cycle: 1 }),
      fixtureOffer({ action: "plant", target: "lily", choice: "", expected_cycle: 1 }),
      fixtureOffer({ action: "harvest", target: "berries", choice: "second", expected_cycle: 2 }),
    ],
  });
  const garden = renderToStaticMarkup(<CampaignPlace {...props} site="garden" />);
  expect(garden).toContain("valley-harvest-berries-second");
  expect(garden).toContain("valley-plant-lily");
  expect(garden).not.toContain("valley-plant-berries");
});

test("a festival waiting for its setting allows staging and withholds collection", () => {
  const props = context({
    owned: ["garden"], construction: { target: "picnic", due_turn: 6 },
    offers: (["meadow", "table", "collect"] as const).map(choice =>
      fixtureOffer({ action: "campaign", target: "picnic", choice, expected_cycle: 8 },
        { site: "garden", blocked: choice === "collect" ? "project_not_ready" : null })),
  });
  const page = renderToStaticMarkup(<CampaignPlace {...props} site="garden" locale="de" />);
  expect(page).toContain("Auf der Wiese");
  expect(page).toContain("Am Tisch");
  expect(page).not.toContain("valley-campaign-picnic-collect");
});

test("a finished study from the result opens its own lab page", () => {
  const props = context({ owned: ["lab"], discoveries: { balance: 6 }, offers: [
    fixtureOffer({ action: "research", target: "balance", choice: "", expected_cycle: 9 }, { blocked: "already_owned" }),
  ] });
  const page = renderToStaticMarkup(<CampaignPlace {...props} site="lab"
    outcome={{ kind: "discovery", target: "balance", due_turn: 6, site: "lab" }} />);
  expect(page).toContain('data-project="balance"');
  expect(page).toContain("Combine grafting and resonance");
});

test("saved pictures retain their colour and festival keepsakes appear at the chosen site", () => {
  const props = context({
    owned: ["tower", "garden"], pictures: { 2: { site: "tower", color: "violet" } }, souvenirs: { picnic: "tower" },
    offers: (["garden", "tower", "ocean"] as const).map(choice =>
      fixtureOffer({ action: "campaign", target: "picture", choice, expected_cycle: 2 }, { site: "castle" })),
  });
  const tower = renderToStaticMarkup(<CampaignPlace {...props} site="tower" />);
  expect(tower).toContain("data-picture-colour=\"violet\"");
  expect(tower).toContain("Picnic rug");
  expect(renderToStaticMarkup(<CampaignPlace {...props} site="garden" />)).not.toContain("Picnic rug");
  const book = renderToStaticMarkup(<CampaignBook {...props} />);
  expect(book).toContain("valley-campaign-picture-ocean");
  expect(book).toContain("valley-campaign-picture-tower");
});

test("placing a festival keepsake leaves the free replay and paid repeat separate", () => {
  const props = context({
    owned: ["garden", "tower", "mill"], completed: { picnic: 1 }, designs: { picnic: "meadow" },
    souvenirs: { picnic: "tower" },
    offers: (["", "meadow", "garden", "tower", "mill"] as const).map(choice =>
      fixtureOffer({ action: "campaign", target: "picnic", choice, expected_cycle: 3 },
        { site: "garden", price: choice ? 0 : 2, turns: choice ? 0 : 1 })),
  });
  const page = renderToStaticMarkup(<CampaignPlace {...props} site="garden" />);
  expect(page).toContain("valley-campaign-picnic-meadow");
  expect(page).toContain("valley-campaign-picnic-tower");
  expect(page).toContain("2 Dragon Embers");
  expect(page).not.toContain("valley-campaign-picnic-table");
});

test("an owned commission keeps both arrangements editable without offering it for purchase", () => {
  const props = context({
    owned: ["pond"], completed: { houseboat: 1 }, designs: { houseboat: "second" },
    offers: (["first", "second"] as const).map(choice =>
      fixtureOffer({ action: "campaign", target: "houseboat", choice, expected_cycle: 3 }, { site: "pond" })),
  });
  const page = renderToStaticMarkup(<CampaignPlace {...props} site="pond" busy />);
  expect(page).toContain("valley-campaign-houseboat-first");
  expect(page).toContain("valley-campaign-houseboat-second");
  expect(page).toContain("Moon sail");
  expect(page).toContain("disabled=\"\"");
  expect(page).not.toContain("Dragon Embers");
});
