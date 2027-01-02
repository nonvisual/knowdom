import { expect, test } from "../../shared/browserProof";
import { proofMessage } from "../../shared/localeProof";
import { emberReadout } from "../../shared/practiceSlotsProof";
import { routeKingdomJourney } from "./kingdomProof";
import { proveReturnAfterWeek } from "./returnJourney";

for (const flow of [
  { locale: "en", item: "garden", pet: "fox", color: "ocean", award: 13 },
  { locale: "de", item: "pond", pet: "turtle", color: "berry", award: 0 },
] as const) {
  test(`simulated valley restoration, safe retry and lesson return in ${flow.locale} @F-013`, async ({ page }, info) => {
    const { locale, item, pet, color, award } = flow;
    const fixture = await routeKingdomJourney(page, item, award);
    const copy = (key: Parameters<typeof proofMessage>[1]) => proofMessage(locale, key);
    const id = (name: string) => page.getByTestId(`kingdom-${name}`);
    const button = (key: Parameters<typeof proofMessage>[1]) => page.getByRole("button", { name: copy(key), exact: true });
    const preview = id("preview");
    const restored = id(`map-${item}`);
    const money = (amount: number) => copy("kingdom.embers").replace("{amount}", String(amount));
    const openTown = async () => {
      await id("open").click();
      await expect(id("town")).toBeVisible();
    };

    await page.setViewportSize({ width: locale === "de" ? 390 : 1120, height: 900 });
    await page.goto(`/kid?lang=${locale}`);
    await openTown();
    await expect(id("balance")).toHaveText(money(5));
    await expect(id("story")).toContainText(copy("kingdom.storyTitle.valley"));
    await id("story-next").click();
    await id(`color-${color}`).click();
    await expect(id(`color-${color}`)).toHaveAttribute("aria-pressed", "true");
    await id("story-next").click();
    await expect(id("story")).toContainText(money(5));
    await id("story-next").click();
    await expect(id("map")).toHaveAttribute("data-color", color);
    await expect(id(`map-pet-${pet}`)).toHaveCount(0);
    await id("dock-colors").click();
    await id("story-replay").click();
    await id("story-next").click();
    await id("story-next").click();
    await expect(id("story")).toContainText(copy("kingdom.storyReplayEnd"));
    await expect(id("story")).not.toContainText(/dein Drache |your dragon /i);
    await id("story-next").click();

    await id("dock-sites").click();
    await page.getByTestId("campaign-category-places").click();
    await id("item-flowers").click();
    await expect(preview.getByRole("definition")).toHaveText([money(2), money(3)]);
    await id("cancel").click();
    await expect(id("panel")).toHaveAttribute("data-panel", "sites");
    await id("item-castle").click();
    await expect(preview).toContainText(copy("kingdom.requirement").replace("{item}", copy("kingdom.item.tower")));
    await id("set-goal").click();
    await expect(preview).toContainText(copy("kingdom.alreadyGoal"));
    await id("cancel").click();
    await id("panel-close").click();
    await expect(id("dock-sites")).toBeFocused();

    await restored.click();
    await expect(preview.getByRole("definition")).toHaveText([money(5), money(0)]);
    await page.screenshot({ path: info.outputPath("kingdom-before-purchase.png") });
    await id("confirm").click();
    if (item === "garden") {
      await expect(preview.getByRole("alert")).toHaveText(copy("kingdom.saveError"));
      // The reply was unreadable after the fixture committed. Even reloading
      // and seeing the restored building must preserve the original receipt key.
      await page.reload();
      await openTown();
      await page.getByTestId("valley-retry-save").click();
      await expect(page.getByTestId("valley-retry-save")).toHaveCount(0);
    } else {
      await expect(preview.getByTestId("valley-restored")).toBeVisible();
      await id("cancel").click();
    }
    await expect(restored).toHaveAttribute("data-owned", "true");
    await expect(id(`map-pet-${pet}`)).toHaveCount(0);
    await expect(id("balance")).toHaveText(money(0));
    await id("close").click();
    await button("missionChoice.resumeMain").click();
    await expect(page.getByRole("img", { name: "27 + 38" })).toBeVisible();
    await button("daily.pause").click();
    await button("missionChoice.resumeMain").click();
    await page.getByRole("textbox", { name: copy("runner.answer") }).fill("65");
    await button("runner.submit").click();
    await button("runner.continue").click();
    await expect(emberReadout(page, award, locale, "runner.reward")).toBeVisible();
    await expect(id("progress")).toContainText(copy("valley.chapter").replace("{count}", "3"));
    await expect(id("result-goal")).toHaveText(copy("kingdom.resultGoal")
      .replace("{item}", copy("kingdom.item.castle")).replace("{saved}", String(award)).replace("{price}", "18"));
    await expect(button("runner.finishToday")).toBeVisible();
    await page.screenshot({ path: info.outputPath("kingdom-lesson-result.png") });
    await button("runner.finishToday").click();
    await expect(emberReadout(page, award, locale)).toBeVisible();
    await button("tablet.lock").click();
    await expect(page.getByRole("heading", { name: copy("tablet.kidHeading") })).toBeVisible();
    await expect(id("open")).toHaveCount(0);
    expect(fixture.writes).toEqual([
      `color:${color}`, "introduce:", "goal:castle", `restore:${item}`,
      ...(item === "garden" ? ["restore:garden"] : []), "attempt", "lock",
    ]);
    expect(fixture.purchaseKeys).toEqual(Array(item === "garden" ? 2 : 1).fill(fixture.purchaseKeys[0]));
  });
}

test("finish a guided lesson and return a simulated week later @F-013", async ({ page }, info) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await proveReturnAfterWeek(page, info);
});
