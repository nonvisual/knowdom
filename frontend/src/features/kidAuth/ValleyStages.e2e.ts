import { expect, test } from "../../shared/browserProof";
import { proofMessage } from "../../shared/localeProof";
import { withFixtureOffers } from "../../shared/fixtures/valley";
import { routeKingdomJourney } from "./kingdomProof";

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
    await town.locator(".valley-building image").evaluateAll(async (layers) => {
      const urls = new Set(layers.map((layer) => (layer as SVGImageElement).href.baseVal));
      await Promise.all([...urls].map(async (url) => {
        const bitmap = new Image();
        bitmap.src = url;
        await bitmap.decode();
      }));
    });
    for (const site of ["ranger_lodge", "lab", "workshop"]) {
      const art = page.getByTestId(`kingdom-map-${site}`).locator(".valley-building");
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
