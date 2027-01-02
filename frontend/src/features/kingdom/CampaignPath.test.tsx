import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";

import { fixtureOffer, fixtureValley } from "../../shared/fixtures/valley";
import type { Valley } from "../../shared/valleySchema";
import { CampaignBook, CampaignPlace } from "./Campaign";
import type { ValleyContext } from "./ValleyActions";

const picnic = fixtureOffer({ action: "campaign", target: "picnic", choice: "", expected_cycle: 1 },
  { site: "garden", price: 2, turns: 2 });

function context(fields: Partial<Valley>): ValleyContext {
  return { locale: "en", act: vi.fn(), select: vi.fn(), busy: false,
    valley: { ...fixtureValley(12), encounters: [], owned: ["garden"], offers: [picnic], ...fields } };
}

test("the first book has four starting points and no duplicated list of building sites", () => {
  const props = context({});
  const book = renderToStaticMarkup(<CampaignBook {...props} />);
  expect(book.match(/data-testid="campaign-category-/g)).toHaveLength(4);
  expect(book).not.toContain("town-sites");
  expect(book).not.toContain("campaign-category-scenes");
  expect(book).toContain("More ideas");
});

test("the book and the garden introduce the picnic together after five lessons and two kinds of harvest", () => {
  for (const fields of [
    { turn: 4, harvested: ["berries", "luminous"] },
    { turn: 5, harvested: ["berries", "berries"] },
    { turn: 12, harvested: [] },
  ] satisfies Partial<Valley>[]) {
    const props = context(fields);
    expect(renderToStaticMarkup(<CampaignBook {...props} />)).not.toContain("campaign-category-festivals");
    expect(renderToStaticMarkup(<CampaignPlace {...props} site="garden" />)).not.toContain("Flower picnic");
  }
  const props = context({ turn: 5, harvested: ["berries", "luminous"] });
  expect(renderToStaticMarkup(<CampaignBook {...props} />)).toContain("campaign-category-festivals");
  const garden = renderToStaticMarkup(<CampaignPlace {...props} site="garden" />);
  expect(garden).toContain("valley-campaign-picnic");
  expect(garden).toContain("decorate your valley");
  expect(garden).toContain("Picnic rug");
});

test("returning players keep their festival without introducing unrelated celebrations", () => {
  for (const fields of [
    { wish: "picnic" }, { construction: { target: "picnic", due_turn: 1 } }, { completed: { picnic: 1 } },
    { designs: { picnic: "table" } }, { arrangements: { picnic: ["meadow"] } }, { souvenirs: { picnic: "garden" } },
  ] satisfies Partial<Valley>[]) {
    const props = context(fields);
    const book = renderToStaticMarkup(<CampaignBook {...props} />);
    expect(book).toContain("campaign-category-festivals");
    expect(book).toContain('data-id="picnic"');
    expect(book).not.toContain('data-id="theatre"');
    expect(renderToStaticMarkup(<CampaignPlace {...props} site="garden" />)).toContain("Picnic rug");
  }
});

test("the dragon path follows the nest, the free search, collection and the child's choice of name", () => {
  const search = fixtureOffer({ action: "search", target: "dragon", choice: "", expected_cycle: 1 },
    { site: "nest", turns: 1 });
  const collect = fixtureOffer({ action: "collect", target: "dragon", choice: "", expected_cycle: 2 }, { site: "nest" });
  const welcome = fixtureOffer({ action: "welcome", target: "dragon", choice: "pip", expected_cycle: null }, { site: "nest" });
  const trip = { target: "dragon", due_turn: 1, keepsake: null } as const;
  for (const [index, fields] of ([
    { owned: [], next_step: fixtureOffer({ action: "restore", target: "nest", choice: "", expected_cycle: null }, { price: 5 }) },
    { next_step: search }, { turn: 1, trip, next_step: collect }, { encounters: ["dragon"], next_step: welcome },
  ] satisfies Partial<Valley>[]).entries()) {
    const props = context({ owned: ["nest"], wish: "dragon", ...fields });
    const book = renderToStaticMarkup(<CampaignBook {...props} />);
    expect(book).toMatch(/Fix nest.*Search for free.*Collect egg.*Give a name/);
    expect(book.match(/data-done="true"/g) ?? []).toHaveLength(index);
    expect(book).toContain(["valley-restore-nest", "valley-search-dragon", "valley-collect-dragon", "valley-link-nest"][index]);
    expect(book).not.toContain("valley-welcome-dragon-pip");
  }
});

test("the dragon wish points to the fox until the ranger returns and the fox is collected", () => {
  for (const turn of [0, 1]) {
    const next_step = fixtureOffer({ action: "collect", target: "fox", choice: "", expected_cycle: 1 },
      { site: "garden", blocked: turn ? null : "project_not_ready" });
    const props = context({ turn, owned: ["garden", "nest"], wish: "dragon", next_step,
      trip: { target: "fox", due_turn: 1, keepsake: null } });
    const book = renderToStaticMarkup(<CampaignBook {...props} />);
    expect(book).toMatch(/aria-current="step"><button[^>]*>.*?Fox<\/button>/);
    expect(book).toContain("valley-link-garden");
    expect(book).not.toContain("Search for free");
  }
  const next_step = fixtureOffer({ action: "search", target: "dragon", choice: "", expected_cycle: 2 },
    { site: "nest", turns: 1 });
  const book = renderToStaticMarkup(<CampaignBook {...context({ wish: "dragon", owned: ["nest"], next_step })} />);
  expect(book).toContain("Search for free");
  expect(book).toContain("valley-search-dragon");
});

test("the current project gets one panel and the other projects stay reachable by name", () => {
  const props = context({ owned: ["castle"], offers: [
    fixtureOffer({ action: "campaign", target: "gallery", choice: "", expected_cycle: 1 }, { site: "castle" }),
    ...(["first", "second"] as const).map(choice =>
      fixtureOffer({ action: "campaign", target: "panorama", choice, expected_cycle: 1 }, { site: "castle" })),
  ] });
  props.valley.next_step = props.valley.offers[1];
  const page = renderToStaticMarkup(<CampaignPlace {...props} site="castle" />);
  expect(page).not.toMatch(/<select|<details/);
  expect(page).toContain("campaign-project-gallery");
  expect(page).toContain('data-project="panorama"');
  expect(page).toContain("Sunlit valley");
  expect(page).toContain("Moonlit mountains");
});
