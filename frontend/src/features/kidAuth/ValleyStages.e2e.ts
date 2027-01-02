import { expect, test } from "../../shared/browserProof";
import { proofMessage } from "../../shared/localeProof";
import { fixtureOffer, withFixtureOffers } from "../../shared/fixtures/valley";
import { routeKingdomJourney } from "./kingdomProof";

test("a dragon wish follows an occupied ranger across saved snapshots @F-013", async ({ page }, info) => {
  const { state, writes } = await routeKingdomJourney(page, "garden", 0);
  state.introduced = true;
  state.owned = ["garden", "nest"];
  state.wish = "dragon";
  await page.setViewportSize({ width: 390, height: 844 });
  const id = (key: string) => page.getByTestId(key);
  for (const stage of ["away", "returned", "collected"]) {
    const collected = stage === "collected";
    state.turn = stage === "away" ? 2 : 3;
    state.trip = collected ? null : { target: "fox", due_turn: 3, keepsake: null };
    state.encounters = collected ? ["fox"] : [];
    state.next_step = collected
      ? fixtureOffer({ action: "search", target: "dragon", choice: "", expected_cycle: 2 }, { site: "nest", turns: 1 })
      : fixtureOffer({ action: "collect", target: "fox", choice: "", expected_cycle: 1 },
        { site: "garden", blocked: stage === "away" ? "project_not_ready" : null });
    state.offers = [state.next_step];
    await page.goto("/kid?lang=en");
    await id("kingdom-open").click();
    await id("kingdom-dock-sites").click();
    const step = id("campaign-wish").locator('[aria-current="step"]');
    await expect(step).toContainText(collected ? "Search for free" : "Fox");
    await id("campaign-wish").locator("img:visible").evaluateAll(images =>
      Promise.all(images.map(image => (image as HTMLImageElement).decode())));
    await page.screenshot({ path: info.outputPath(`fox-${stage}.png`), animations: "disabled" });
    if (!collected) {
      await step.getByRole("button").click();
      await expect(id("kingdom-preview")).toHaveAttribute("data-site", "garden");
    }
  }
  expect(writes).toEqual([]);
});

for (const pinned of [true, false]) test(`saved egg before repair, pinned: ${pinned} @F-013`, async ({ page }, info) => {
  const { state, writes } = await routeKingdomJourney(page, "garden", 0);
  state.introduced = true;
  const balance = pinned ? 0 : 5;
  state.balance = balance;
  state.encounters = ["dragon"];
  state.owned = ["garden"];
  state.crop = { target: "berries", due_turn: state.turn };
  state.forecast = [{ kind: "harvest", site: "garden", ...state.crop }];
  const welcome = fixtureOffer({ action: "welcome", target: "dragon", choice: "spark", expected_cycle: null }, { site: "nest" });
  state.wish = pinned ? "dragon" : null;
  state.next_step = pinned ? welcome : null;
  state.offers = [welcome, fixtureOffer({ action: "welcome", target: "dragon", choice: "pip", expected_cycle: null },
    { site: "nest" })];
  const id = (key: string) => page.getByTestId(key);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/kid?lang=en");
  await id("kingdom-open").click();
  if (pinned) {
    await id("campaign-news").click();
    await expect(id("valley-naming")).toBeVisible();
    await id("kingdom-cancel").click();
  }
  await id("kingdom-dock-sites").click();
  if (!pinned) {
    await id("campaign-category-friends").click();
    await id("campaign-goal-dragon").click();
    await expect(id("valley-link-nest")).toContainText("Give a name");
  }
  await expect(id("campaign-book")).not.toContainText(/Fix nest|Mend the nest|Search for free/);
  await expect(id("valley-restore-nest")).toHaveCount(0);
  await id("valley-link-nest").click();
  await expect(id("kingdom-preview")).not.toContainText("Mend the nest");
  await expect(id("kingdom-confirm")).not.toBeVisible();
  await id("valley-naming").locator("img.nest-egg").evaluate((image: HTMLImageElement) => image.decode());
  await page.screenshot({ path: info.outputPath("legacy-egg.png"), animations: "disabled" });
  await id("valley-name-spark").click();
  await id("valley-welcome").click();
  await expect(id("kingdom-map-pet-dragon")).toBeVisible();
  await page.reload();
  await id("kingdom-open").click();
  await expect(id("kingdom-map-pet-dragon")).toBeVisible();
  await expect(id("kingdom-balance")).toContainText(`${balance} Dragon Embers`);
  await id("kingdom-dock-sites").click();
  await id("campaign-category-friends").click();
  await id("campaign-goal-dragon").click();
  await expect(id("campaign-book")).toContainText("Spark");
  await expect(id("campaign-book")).not.toContainText(/Give a name|Mend the nest|Search for free/);
  await id("valley-link-nest").click();
  await expect(id("kingdom-preview")).not.toContainText("Mend the nest");
  await expect(id("valley-naming")).toHaveCount(0);
  await id("valley-care-dragon").locator("img:visible").evaluateAll(images =>
    Promise.all(images.map(image => (image as HTMLImageElement).decode())));
  await page.screenshot({ path: info.outputPath("legacy-return.png"), animations: "disabled" });
  expect(writes).toEqual(["welcome:dragon"]);
});

test("illustrated valley at three stages with simulated ownership @F-013", async ({ page }, info) => {
  const { state, writes } = await routeKingdomJourney(page, "garden", 13);
  state.introduced = true;
  await page.emulateMedia({ reducedMotion: "reduce" });
  const town = page.getByTestId("kingdom-map");
  for (const stage of ["inherited", "growing", "restored"] as const) {
    if (stage === "growing") {
      state.owned = ["garden", "bridge", "tower", "pond", "market", "banner"];
      state.turn = 12;
      state.balance = 15;
      state.color = "ocean";
    } else if (stage === "restored") {
      state.owned = withFixtureOffers(state).offers.flatMap(({ command }) =>
        command.action === "restore" ? [command.target] : []);
      state.turn = 40;
      state.balance = 0;
      state.styles = {
        garden: { level: 2, finish: "grove", finishes: ["original", "grove"] },
        lab: { level: 2, finish: "starlight", finishes: ["original", "starlight"] },
        ranger_lodge: { level: 2, finish: "original", finishes: ["original"] },
        workshop: { level: 2, finish: "grove", finishes: ["original", "grove"] },
        castle: { level: 2, finish: "starlight", finishes: ["original", "starlight"] },
      };
      state.discoveries = { luminous_plants: 10, invention: 11 };
      state.crop = { target: "berries", due_turn: 40 };
      state.forecast = [{ kind: "harvest", target: "berries", site: "garden", due_turn: 40 }];
    }
    await page.goto("/kid?lang=de");
    await page.getByTestId("kingdom-open").click();
    await expect(town.getByRole("button")).toHaveCount(15);
    await expect(town.locator('[data-owned="true"]')).toHaveCount(state.owned.length);
    await town.locator("img").evaluateAll((images) =>
      Promise.all(images.map((image) => (image as HTMLImageElement).decode())));
    await expect(town.locator(".kingdom-star, .valley-map-event, .valley-finish-seal, .valley-annex")).toHaveCount(0);
    await expect(town.locator("img.kingdom-site-art")).toHaveCount(15);
    for (const site of ["ranger_lodge", "lab", "workshop"]) {
      const art = page.getByTestId(`kingdom-map-${site}`).locator("img.kingdom-site-art");
      await expect(art).toHaveAttribute("src", new RegExp(`${site}-${stage === "restored" ? "2" : "before"}`));
      await expect(art).toHaveAttribute("data-stage", stage === "restored" ? "2" : "ruin");
    }
    for (const [width, height] of [[1024, 800], [390, 844]]) {
      await page.setViewportSize({ width, height });
      for (const button of await town.getByRole("button").all()) {
        await button.click({ trial: true, timeout: 2000 });
      }
      await page.mouse.move(0, 0);
      await page.screenshot({ path: info.outputPath(`valley-${stage}-${width}.png`) });
    }
    if (stage === "inherited") {
      await page.getByTestId("kingdom-map-mill").click();
      const preview = page.getByTestId("kingdom-preview");
      await preview.getByRole("button", { name: /Brücke/ }).press("Enter");
      await expect(preview.getByRole("heading", { name: proofMessage("de", "kingdom.item.bridge") })).toBeFocused();
      await page.keyboard.press("Escape");
    } else if (stage === "restored") {
      await page.getByTestId("kingdom-dock-colors").click();
      await page.getByTestId("kingdom-winter").click();
      await page.getByTestId("kingdom-panel-close").click();
      await expect(town).toHaveAttribute("data-light", "winter");
    }
  }
  expect(writes).toEqual([]);
});
