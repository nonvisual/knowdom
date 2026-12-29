import { expect, test } from "../../shared/browserProof";
import { routeKingdomJourney } from "./kingdomProof";

test("illustrated valley at three stages with simulated ownership @F-013", async ({ page }, info) => {
  const { state, writes } = await routeKingdomJourney(page, "garden", 13);
  state.introduced = true;
  await page.emulateMedia({ reducedMotion: "reduce" });
  const town = page.getByTestId("kingdom-map");
  for (const stage of ["inherited", "growing", "restored"] as const) {
    if (stage === "growing") {
      state.owned = ["garden", "bridge", "tower", "pond", "market", "banner"];
      state.lessons = 12;
      state.balance = 15;
      state.color = "ocean";
    } else if (stage === "restored") {
      state.owned = state.catalogue.map(({ item }) => item);
      state.lessons = 40;
      state.balance = 0;
    }
    await page.goto("/kid?lang=en");
    await page.getByTestId("kingdom-open").click();
    await expect(town.getByRole("button")).toHaveCount(12);
    await expect(town.locator('[data-owned="true"]')).toHaveCount(state.owned.length);
    await town.locator("img").evaluateAll((images) =>
      Promise.all(images.map((image) => (image as HTMLImageElement).decode())));
    for (const [width, height] of [[1280, 800], [390, 844]]) {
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
      await preview.getByRole("button", { name: /Bridge/ }).press("Enter");
      await expect(preview.getByRole("heading", { name: "Bridge" })).toBeFocused();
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
