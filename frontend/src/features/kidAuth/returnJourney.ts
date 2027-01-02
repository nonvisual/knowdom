import { setTimeout } from "node:timers/promises";
import type { Page, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { answer } from "../../shared/curriculumAnswerProof";
import { emberReadout, sideChooser } from "../../shared/practiceSlotsProof";
import { lessonDay, returnDay, routeKingdomReturn } from "./kingdomReturnProof";

export async function proveReturnAfterWeek(page: Page, info: TestInfo) {
  test.setTimeout(60_000);
  info.annotations.push({
    type: "Evidence boundary",
    description: "Real browser and UI requests; fictional family, dates, balance, lesson progress and ownership. No real ledger or observations of child motivation, reminders or confusion.",
  });
  const { writes, returnAfterWeek } = await routeKingdomReturn(page);
  const id = (name: string) => page.getByTestId(`kingdom-${name}`);
  const button = (name: string) => page.getByRole("button", { name, exact: true });
  const preview = id("preview");
  const map = id("map");
  const goal = id("goal-progress");
  const garden = id("map-garden");
  const home = "/kid?lang=en";
  const show = async (stage: string, fullPage = false) => {
    // Pause on verified screens so the recording can be read.
    await page.locator("img:visible").evaluateAll((images) =>
      Promise.all(images.map((image) => (image as HTMLImageElement).decode())));
    await page.screenshot({ path: info.outputPath(`263-${stage}.png`), fullPage });
    await setTimeout(1200);
  };
  const titleCard = async (title: string, detail: string, stage: string) => {
    await page.goto("about:blank");
    await page.setContent(`<body style="display:grid;place-content:center;text-align:center;background:#14291c;color:#fff4d2;font:26px system-ui">
      <main><p>#263 · Synthetic Playwright walkthrough</p><h1>${title}</h1><p>${detail}</p>
      <p>Simulated dates, balance, lesson progress and ownership. No real ledger writes.</p></main>
    </body>`);
    await show(stage);
  };
  const openTown = async () => {
    await id("open").click();
    await expect(map).toBeVisible();
  };
  const openPanel = async (name: "sites" | "goal" | "companions") => {
    const dock = id(`dock-${name}`);
    if (await dock.getAttribute("aria-expanded") !== "true") await dock.click();
    await expect(id("panel")).toHaveAttribute("data-panel", name);
    if (name === "sites" && !await id("item-garden").isVisible()) {
      await page.getByTestId("campaign-category-places").click();
    }
  };
  const expectGoal = async (name: string, saved: number, price: number) => {
    await expect(goal.getByText(name, { exact: true })).toBeVisible();
    await expect(goal.getByText(`${saved} of ${price} Dragon Embers saved`)).toBeVisible();
    await expect(goal.getByRole("progressbar")).toHaveAttribute("value", String(saved));
    await expect(goal.getByRole("progressbar")).toHaveAttribute("max", String(price));
  };
  const kingdomWrite = (action: string, target: string) => ({
    path: "/kingdom/valley", body: { action, target, choice: "", expected_cycle: null },
  });
  const beforeReturn = [
    kingdomWrite("restore", "flowers"), kingdomWrite("goal", "garden"),
    { path: "/missions/main", body: { practice_date: lessonDay } },
    { path: "help", exercise: 0, body: { kind: "hint" } },
    { path: "help", exercise: 0, body: { kind: "example" } },
    { path: "attempts", exercise: 0, answer: "523", phase: 1 },
    { path: "attempts", exercise: 0, answer: "623", phase: 2 },
    ...["26", "38", "55", "58", "55"].map((answer, i) => ({ path: "attempts", exercise: i + 1, answer, phase: 1 })),
  ];

  await test.step("Buy flowers, then choose a goal within one ordinary lesson", async () => {
    await titleCard(`Lesson day · ${lessonDay}`, "One prepared practice day; the family and treasury are fixtures.", "00-synthetic-lesson-day");
    await page.goto(home);
    await expect(emberReadout(page, 5)).toBeVisible();
    await openTown();
    await expect(id("map-tower")).toHaveAttribute("data-owned", "true");
    await openPanel("sites");
    await id("item-flowers").click();
    await expect(preview.getByRole("heading")).toHaveText("Wildflowers");
    await expect(preview.getByRole("definition")).toHaveText(["2 Dragon Embers", "3 Dragon Embers"]);
    await show("01-first-purchase-preview");
    await id("confirm").click();
    await expect(id("map-flowers")).toHaveAttribute("data-owned", "true");
    await expect(id("map-nest")).toHaveAttribute("data-owned", "true");
    await expect(id("balance")).toHaveText("3 Dragon Embers");
    await id("cancel").click();
    await openPanel("sites");
    await id("item-garden").click();
    await expect(preview.getByRole("heading")).toHaveText("Garden");
    await expect(preview.getByText("You need 2 more Dragon Embers.")).toBeVisible();
    await expect(preview.getByText(/Restore first/)).toHaveCount(0);
    await expect(id("confirm")).toHaveCount(0);
    await id("set-goal").click();
    await id("cancel").click();
    await openPanel("goal");
    await expectGoal("Garden", 3, 5);
    await show("02-chosen-attainable-goal");
    await id("close").click();
  });

  await test.step("Try a hint and a separate example, retry and finish just one main lesson", async () => {
    await page.setViewportSize({ width: 820, height: 900 });
    await button("Start main mission").click();
    const active = page.getByRole("img", { name: "247 + 386" });
    const coaching = page.locator(".kid-mission-resume[role=status]");
    await expect(active).toBeVisible();
    await button("Give me a hint").click();
    await expect(coaching).toContainText("Split the second number into hundreds, tens and ones.");
    await expect(coaching).not.toContainText(/\d/);
    await show("03-guidance");
    await button("Show me an example").click();
    await expect(coaching).toContainText("Worked example");
    await expect(coaching).toContainText("138 = 100 + 30 + 8");
    await expect(coaching).toContainText("Get to 400 first.");
    await expect(coaching).toContainText("387 + 13 = 400");
    await expect(coaching).toContainText("Get to 420 first.");
    await expect(coaching).toContainText("417 + 3 = 420");
    await expect(coaching).toContainText("287 + 138 = 425");
    await expect(coaching).not.toContainText(/247|386|633/);
    await expect(active).toBeVisible();
    await show("03-worked-example-en", true);
    await button("Deutsch").click();
    await expect(coaching).toContainText("Rechne erst bis 400.");
    await expect(coaching).toContainText("287 + 138 = 425");
    await show("03-worked-example-de", true);
    await button("English").click();
    const entry = page.getByRole("textbox", { name: "Your answer" });
    await entry.fill("523");
    await button("Check answer").click();
    await expect(page.getByRole("status")).toContainText("Not quite");
    await button("Continue").click();
    await expect(active).toBeVisible();
    await expect(coaching).toContainText("287 + 138 = 425");
    await entry.fill("623");
    await button("Check answer").click();
    await expect(page.getByRole("status")).toContainText("The answer is: 633");
    await show("04-answer-after-retry");
    await button("Continue").click();
    for (let question = 1; question < 6; question++) await answer(page);

    await expect(emberReadout(page, 10, "en", "runner.reward")).toBeVisible();
    await expect(emberReadout(page, 13, "en", "runner.balance")).toBeVisible();
    await expect(id("progress")).toContainText("Valley chapter 3");
    await expect(id("result-goal")).toHaveText("Saving for Garden: 5 of 5 Dragon Embers.");
    await expect(page.getByText("You can stop here for today.", { exact: true })).toBeVisible();
    await expect(button("Finish for today")).toBeEnabled();
    await show("05-reward-and-finish-choice");
    await button("Finish for today").click();
    await expect(page.getByText("Done for today!", { exact: true })).toBeVisible();
    await expect(emberReadout(page, 13)).toBeVisible();
    await expect(button("Start main mission")).toHaveCount(0);
    await expect(sideChooser(page).open).toBeEnabled();
    expect(writes).toEqual(beforeReturn);
    await show("06-done-without-extra-practice");
  });

  await test.step("Open the app seven simulated days later with progress intact", async () => {
    await titleCard(`Return day · ${returnDay}`, "Seven days later in the fixture; no practice or purchases in between.", "07-simulated-week-away");
    returnAfterWeek();
    const homeResponse = page.waitForResponse((response) =>
      response.url().endsWith("/api/v1/kid/practice/home") && response.request().method() === "GET");
    await page.goto(home);
    expect(await (await homeResponse).json()).toMatchObject({ practice_date: returnDay, main: { status: "ready" } });
    await expect(button("Start main mission")).toBeEnabled();
    await expect(emberReadout(page, 13)).toBeVisible();
    await openTown();
    await expect(id("balance")).toHaveText("13 Dragon Embers");
    await expect(id("map-flowers")).toHaveAttribute("data-owned", "true");
    await expect(garden).toHaveAttribute("data-owned", "false");
    await openPanel("companions");
    await expect(id("map-pet-dragon").locator("img")).toHaveAttribute("data-growth", "10");
    await id("pet-dragon").click();
    await expect(page.getByTestId("valley-naming")).toContainText("Your old friend is still here.");
    await show("08-preserved-lesson-progress");
    await id("cancel").click();
    await openPanel("goal");
    await expectGoal("Garden", 5, 5);
    await show("09-preserved-goal-and-balance");
    expect(writes).toEqual(beforeReturn);
  });

  await test.step("Restore the saved Garden once and choose the next goal without another lesson", async () => {
    await button("See this site").click();
    await expect(preview.getByRole("heading")).toHaveText("Garden");
    await expect(preview.getByRole("definition")).toHaveText(["5 Dragon Embers", "8 Dragon Embers"]);
    await show("10-saved-goal-purchase-preview");
    await id("confirm").click();
    await expect(garden).toHaveAttribute("data-owned", "true");
    await expect(id("balance")).toHaveText("8 Dragon Embers");
    await id("cancel").click();
    await openPanel("goal");
    await expect(goal.getByText(/Want to save for something/)).toBeVisible();
    await openPanel("sites");
    await id("item-garden").click();
    await expect(preview.getByTestId("valley-restored")).toHaveText("Restored");
    await expect(id("confirm")).toHaveCount(0);
    await show("11-restored-no-second-purchase");
    await id("cancel").click();
    await id("item-castle").click();
    await expect(preview.getByRole("heading")).toHaveText("Castle");
    await id("set-goal").click();
    await id("cancel").click();
    await openPanel("goal");
    await expectGoal("Castle", 8, 18);
    await expect(id("balance")).toHaveText("8 Dragon Embers");
    await expect(garden).toHaveAttribute("data-owned", "true");
    await show("12-new-choice");
    await page.reload();
    await openTown();
    await expect(garden).toHaveAttribute("data-owned", "true");
    await expect(id("balance")).toHaveText("8 Dragon Embers");
    await openPanel("goal");
    await expectGoal("Castle", 8, 18);
    expect(writes).toEqual([...beforeReturn, kingdomWrite("restore", "garden"), kingdomWrite("goal", "castle")]);
  });

  // Playwright saves video.webm when it tears down the test context.
  expect(page.video()).not.toBeNull();
}
