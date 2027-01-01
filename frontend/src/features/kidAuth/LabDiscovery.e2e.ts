import { expect, test } from "../../shared/browserProof";
import { fixtureOffer } from "../../shared/fixtures/valley";
import { routeKingdomJourney } from "./kingdomProof";

test("return to a discovery and start the remaining study @F-013", async ({ page }, info) => {
  const { state, writes } = await routeKingdomJourney(page, "lab", 13);
  state.introduced = true;
  state.owned = ["lab"];
  state.discoveries = { invention: 2 };
  state.balance = 1;
  state.research_cycle = 1;
  const offer = fixtureOffer({ action: "research", target: "luminous_plants", choice: "", expected_cycle: 1 },
    { site: "lab", price: 2, turns: 2, requires_sites: ["lab"], blocked: "insufficient_embers" });
  state.offers = [offer];
  await page.setViewportSize({ width: 390, height: 844 });
  const open = async () => {
    await page.getByTestId("kingdom-open").click();
    await page.getByTestId("kingdom-map-lab").click();
  };
  await page.goto("/kid?lang=en");
  await open();
  const lab = page.locator('[data-station="lab"]');
  await expect(lab.getByRole("status")).toContainText("You discovered: Inventions");
  await expect(lab).toContainText("Next discovery: Glow plants");
  await expect(lab.getByRole("button", { name: /Start research/ })).toHaveCount(0);
  await expect(lab).toContainText("You need 1 more Dragon Ember.");
  await expect(lab).toContainText("Earn Dragon Embers in lessons");
  await page.screenshot({ path: info.outputPath("lab-shortfall.png") });
  state.balance = 2;
  offer.blocked = null;
  await page.reload();
  await open();
  await page.screenshot({ path: info.outputPath("lab-ready.png") });
  await lab.getByRole("button", { name: /Start research: Glow plants/ }).click();
  await expect(lab.getByRole("status")).toContainText("Finish 2 more lessons");
  await page.goto("/kid?lang=de");
  await open();
  await expect(lab.getByRole("status")).toContainText("Noch 2 Missionen");
  await page.screenshot({ path: info.outputPath("lab-active-de.png") });
  expect(writes).toEqual(["research:luminous_plants"]);
});
