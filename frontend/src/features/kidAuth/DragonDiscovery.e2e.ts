import { expect, test } from "../../shared/browserProof";
import { fixtureOffer } from "../../shared/fixtures/valley";
import { routeKingdomJourney } from "./kingdomProof";

for (const [place, label, pinned] of [
  ["pond", "Reed Island", false], ["garden", "Fox", false],
  ["ranger_lodge", "Ranger", false], ["ranger_lodge", "Ranger", true],
] as const) {
  const expedition = place === "pond";
  const scale = place === "ranger_lodge";
  const animal = scale ? "dragon" : "fox";
  const keepsake = scale ? "scale" : null;
  const trip = expedition ? null : { target: animal, due_turn: 3, keepsake } as const;
  const journey = expedition ? { target: "island", due_turn: 3 } as const : null;
  test(`Dragon follows the ranger to ${place} and back, pinned ${pinned} @F-013`, async ({ page }, info) => {
    const { state, writes } = await routeKingdomJourney(page, "garden", 0);
    state.introduced = true;
    state.owned = ["garden", "pond", "nest", "ranger_lodge"];
    state.wish = pinned ? "dragon" : null;
    const id = (key: string) => page.getByTestId(key);
    await page.setViewportSize({ width: 390, height: 844 });
    for (const stage of ["away", "returned", "collected"]) {
      const collected = stage === "collected";
      state.turn = stage === "away" ? 2 : 3;
      state.trip = collected ? null : trip;
      state.expedition = collected ? null : journey;
      const search = fixtureOffer({ action: "search", target: "dragon", choice: "", expected_cycle: 2 },
        { site: "nest", turns: 1, blocked: collected ? null : "project_busy" });
      const finish = fixtureOffer(expedition
        ? { action: "campaign", target: "island", choice: "collect", expected_cycle: 1 }
        : { action: "collect", target: animal, choice: "", expected_cycle: 1 },
      { site: place, blocked: stage === "away" ? "project_not_ready" : null });
      state.offers = collected ? [search] : [search, finish];
      state.next_step = pinned ? (collected ? search : finish) : null;
      await page.goto("/kid?lang=en");
      await id("kingdom-open").click();
      if (expedition && !collected) {
        await id("kingdom-map-nest").click();
        await expect(id("kingdom-preview").getByTestId("valley-link-pond")).toBeVisible();
        await id("kingdom-cancel").click();
      }
      await id("kingdom-dock-sites").click();
      if (!pinned) {
        await id("campaign-category-friends").click();
        await id("campaign-goal-dragon").click();
      }
      const book = id("campaign-book");
      const step = book.locator('[aria-current="step"]');
      if (stage === "away") {
        await expect(book).toContainText("The ranger is already following another trail.");
        await expect(book).toContainText("after 1 lesson");
      }
      await expect(step).toContainText(collected ? "Search for free" : label);
      await expect(id("valley-search-dragon")).toHaveCount(collected ? 1 : 0);
      await expect(id(`valley-link-${collected ? "nest" : place}`)).toBeVisible();
      await book.locator("img:visible").evaluateAll(images =>
        Promise.all(images.map(image => (image as HTMLImageElement).decode())));
      await page.screenshot({ path: info.outputPath(`${place}-${stage}.png`), animations: "disabled" });
      if (!collected) {
        await step.getByRole("button").click();
        await expect(id("kingdom-preview")).toHaveAttribute("data-site", place);
      }
    }
    expect(writes).toEqual([]);
  });
}
