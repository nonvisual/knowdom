import { expect, test } from "../../shared/browserProof";
import type { Locale } from "../../shared/i18n/messages";
import { proofMessage } from "../../shared/localeProof";
import { emberReadout, sideChooser } from "../../shared/practiceSlotsProof";
import { routeKingdomJourney } from "./kingdomProof";
import { proveReturnAfterWeek } from "./returnJourney";

function kingdomCopy(locale: Locale) {
  const copy = (key: Parameters<typeof proofMessage>[1]) => proofMessage(locale, key);
  return {
    resume: copy("missionChoice.resumeMain"),
    start: copy("missionChoice.startMain"),
    valley: copy("kingdom.storyTitle.valley"),
    dragon: copy("kingdom.storyTitle.dragon"),
    inheritance: copy("kingdom.storyTitle.inheritance"),
    embers: copy("kingdom.embers"),
    hatchling: copy("kingdom.dragon.0"),
    littleDragon: copy("kingdom.dragon.3"),
    saveError: copy("kingdom.saveError"),
    requirement: copy("kingdom.requirement"),
    shortfall: copy("kingdom.shortfall"),
    restored: copy("kingdom.restored"),
    pause: copy("daily.pause"),
    answer: copy("runner.answer"),
    submit: copy("runner.submit"),
    continue: copy("runner.continue"),
    lessonTotal: copy("kingdom.lessonTotal"),
    resultGoal: copy("kingdom.resultGoal"),
    cap: copy("practice.capReached"),
    stop: copy("kingdom.stopAfterLesson"),
    complete: copy("runner.complete"),
    finish: copy("runner.finishToday"),
    lock: copy("tablet.lock"),
    signIn: copy("tablet.kidHeading"),
    garden: copy("kingdom.item.garden"),
    pond: copy("kingdom.item.pond"),
    tower: copy("kingdom.item.tower"),
    castle: copy("kingdom.item.castle"),
  };
}

for (const flow of [
  { locale: "en", currency: "Dragon Embers", item: "garden", price: 5, pet: "fox", color: "ocean", award: 13 },
  { locale: "de", currency: "Drachenglut", item: "pond", price: 5, pet: "turtle", color: "berry", award: 0 },
] as const) {
  test(`synthetic kingdom restoration and lesson return in ${flow.locale} @F-013`, async ({ page }, testInfo) => {
    test.setTimeout(60_000);
    const { locale, currency, item, price, pet, color, award } = flow;
    const normalStory = locale === "en";
    const fixture = await routeKingdomJourney(page, item, award);
    const copy = kingdomCopy(locale);
    const id = (name: string) => page.getByTestId(`kingdom-${name}`);
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const preview = id("preview");
    const panel = id("panel");
    const balance = id("balance");
    const restored = id("map").locator(`[data-item="${item}"]`);
    const resume = button(copy.resume);
    const savedBefore = 5 - price;
    const savedAfter = savedBefore + award;
    const money = (amount: number) => copy.embers.replace("{amount}", String(amount));
    const openTown = async () => {
      await id("open").click();
      await expect(id("town")).toBeVisible();
    };
    const openPanel = async (name: "sites" | "companions" | "colors" | "goal") => {
      const dock = id(`dock-${name}`);
      await dock.click();
      await expect(dock).toHaveAttribute("aria-expanded", "true");
      await expect(panel).toHaveAttribute("data-panel", name);
    };
    const closePanel = async () => {
      await id("panel-close").click();
      await expect(panel).toHaveCount(0);
    };

    await page.setViewportSize({ width: locale === "de" ? 390 : 1120, height: 900 });
    await page.goto(`/kid?lang=${locale}`);
    await expect(resume).toBeEnabled();
    await expect(sideChooser(page, locale).open).toBeEnabled();
    await openTown();
    await expect(balance).toHaveText(money(5));
    await expect(balance).toContainText(currency);
    await expect(id("story")).toContainText(copy.valley);
    await id("story-next").click();
    await expect(id("story")).toContainText(copy.dragon);
    if (normalStory) {
      await id(`color-${color}`).click();
      await expect(id(`color-${color}`)).toHaveAttribute("aria-pressed", "true");
      await id("story-next").click();
      await expect(id("story")).toContainText(copy.inheritance);
      await expect(id("story")).toContainText(`5 ${currency}`);
      await id("story-next").click();
    } else {
      await id("close").click();
      await expect(resume).toBeEnabled();
      expect(fixture.writes).toEqual([]);
      await page.reload();
      await openTown();
      await expect(id("story")).toContainText(copy.valley);
      await id("story-next").click();
      await id("story-next").click();
      await expect(id("story")).toContainText(`5 ${currency}`);
      await id("story-skip").click();
      await expect(id("story")).toHaveCount(0);
    }
    await openPanel("colors");
    if (!normalStory) await id(`color-${color}`).click();
    await expect(id(`color-${color}`)).toHaveAttribute("aria-pressed", "true");
    await expect(id("map")).toHaveAttribute("data-color", color);
    await expect(id("color-gold")).toHaveCSS("--swatch", "#dbac4b");
    await closePanel();
    await expect(id("dock-colors")).toBeFocused();
    const artwork = await restored.locator(".kingdom-site-illustration").boundingBox();
    if (!artwork) throw new Error("Missing restoration illustration");
    await page.mouse.click(artwork.x + artwork.width / 2, artwork.y + artwork.height * .69);
    await expect(preview).toBeVisible();
    await expect(preview.getByRole("heading")).toHaveText(copy[item]);
    await id("cancel").click();
    await openPanel("companions");
    await expect(id("pet-dragon")).toHaveAttribute("aria-pressed", "true");
    await expect(id("map-pet-dragon")).toBeVisible();
    await expect(id(`map-pet-${pet}`)).toHaveCount(0);
    await expect(id("dragon-progress")).toContainText(copy.hatchling);
    await page.keyboard.press("Escape");
    await expect(panel).toHaveCount(0);
    await expect(id("dock-companions")).toBeFocused();

    // Cancel a different purchase after seeing both price and remaining Embers.
    await openPanel("sites");
    await id("item-flowers").click();
    await expect(preview.getByRole("definition")).toHaveText([money(2), money(3)]);
    await id("cancel").click();
    await expect(preview).toHaveCount(0);
    await expect(panel).toHaveAttribute("data-panel", "sites");
    await expect(balance).toHaveText(money(5));

    await openPanel("companions");
    await expect(id(`pet-${pet}`)).toContainText(copy[item]);
    await id(`pet-${pet}`).click();
    await expect(preview.getByRole("heading")).toHaveText(copy[item]);
    await expect(preview.getByRole("definition")).toHaveText([money(price), money(savedBefore)]);
    await page.screenshot({ path: testInfo.outputPath("kingdom-before-purchase.png") });
    await id("confirm").click();
    if (normalStory) {
      await expect(preview.getByRole("alert")).toHaveText(copy.saveError);
      await id("confirm").click();
    }
    await expect(preview).toHaveCount(0);
    await expect(panel).toHaveCount(0);
    await expect(restored).toHaveAttribute("data-owned", "true");
    await expect(balance).toHaveText(money(savedBefore));
    await openPanel("companions");
    await id(`pet-${pet}`).click();
    await expect(id(`pet-${pet}`)).toHaveAttribute("aria-pressed", "true");
    await expect(id(`map-pet-${pet}`)).toHaveAttribute("data-favorite", "true");

    await openPanel("sites");
    await id("item-castle").click();
    await expect(preview).toContainText(copy.requirement.replace("{item}", copy.tower));
    await expect(preview).toContainText(copy.shortfall.replace("{amount}", String(18 - savedBefore)));
    await expect(id("confirm")).toHaveCount(0);
    await id("set-goal").click();
    await expect(preview).toHaveCount(0);
    await expect(panel).toHaveCount(0);
    await openPanel("goal");
    const progress = id("goal-progress").getByRole("progressbar");
    await expect(progress).toHaveAttribute("value", String(savedBefore));
    await expect(progress).toHaveAttribute("max", "18");
    await expect(balance).toHaveText(money(savedBefore));
    await page.screenshot({ path: testInfo.outputPath("kingdom-goal.png") });
    await closePanel();

    const checkSavedTown = async (saved: number) => {
      await expect(id("story")).toHaveCount(0);
      await expect(balance).toHaveText(money(saved));
      await expect(restored).toHaveAttribute("data-owned", "true");
      await expect(id("map")).toHaveAttribute("data-color", color);
      await expect(id(`map-pet-${pet}`)).toHaveAttribute("data-favorite", "true");
      await openPanel("goal");
      await expect(progress).toHaveAttribute("value", String(saved));
      await openPanel("colors");
      await expect(id(`color-${color}`)).toHaveAttribute("aria-pressed", "true");
    };
    await id("close").click();
    await expect(emberReadout(page, savedBefore, locale)).toBeVisible();
    await page.reload();
    await expect(emberReadout(page, savedBefore, locale)).toBeVisible();
    await openTown();
    await checkSavedTown(savedBefore);
    await id("story-replay").click();
    await expect(id("story")).toContainText(copy.valley);
    await id("story-skip").click();
    await checkSavedTown(savedBefore);
    await openPanel("sites");
    await id(`item-${item}`).click();
    await expect(preview.getByRole("status")).toHaveText(copy.restored);
    await expect(id("confirm")).toHaveCount(0);
    await id("cancel").click();
    await expect(panel).toHaveAttribute("data-panel", "sites");
    await closePanel();
    await id("close").click();
    await expect(id("town")).toHaveCount(0);

    await resume.click();
    await expect(page.getByRole("img", { name: "27 + 38" })).toBeVisible();
    await expect(page.getByRole("progressbar")).toHaveAttribute("value", "11");
    await button(copy.pause).click();
    await expect(resume).toBeEnabled();
    await resume.click();
    await page.getByRole("textbox", { name: copy.answer }).fill("65");
    await button(copy.submit).click();
    await button(copy.continue).click();
    await expect(page.getByRole("heading", { name: copy.complete, exact: true })).toBeVisible();
    await expect(emberReadout(page, award, locale, "runner.reward")).toBeVisible();
    await expect(emberReadout(page, savedAfter, locale, "runner.balance")).toBeVisible();
    await expect(id("progress")).toContainText(copy.lessonTotal.replace("{count}", "3"));
    await expect(id("result-goal")).toHaveText(copy.resultGoal
      .replace("{item}", copy.castle).replace("{saved}", String(savedAfter)).replace("{price}", "18"));
    if (!award) await expect(page.getByText(copy.cap, { exact: true })).toBeVisible();
    await expect(page.getByText(copy.stop, { exact: true })).toBeVisible();
    await expect(button(copy.finish)).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("kingdom-lesson-result.png") });

    await openTown();
    await checkSavedTown(savedAfter);
    await openPanel("companions");
    await expect(id("dragon-progress")).toContainText(copy.littleDragon);
    await closePanel();
    await id("close").click();
    await button(copy.finish).click();
    await expect(resume).toHaveCount(0);
    await expect(button(copy.start)).toHaveCount(0);
    await expect(emberReadout(page, savedAfter, locale)).toBeVisible();
    await button(copy.lock).click();
    await expect(page.getByRole("heading", { name: copy.signIn })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: copy.signIn })).toBeVisible();
    await expect(id("open")).toHaveCount(0);
    expect(fixture.writes).toEqual([
      ...(normalStory ? [`color:${color}`, "introduce:", `buy:${item}`] : ["introduce:", `color:${color}`]),
      `buy:${item}`, `companion:${pet}`, "goal:castle", "attempt", "lock",
    ]);
    expect(fixture.purchaseKeys).toEqual(Array(normalStory ? 2 : 1).fill(fixture.purchaseKeys[0]));
  });
}

test("finish a guided lesson and return a week later @F-013", async ({ page }, info) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await proveReturnAfterWeek(page, info);
});
