import { setTimeout } from "node:timers/promises";
import type { Page, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { answer, visibleTask } from "../../shared/curriculumAnswerProof";
import { emberReadout } from "../../shared/practiceSlotsProof";

export async function showKingdomAndLesson(kid: Page, info: TestInfo) {
  const id = (name: string) => kid.getByTestId(`kingdom-${name}`);
  const button = (name: string) => kid.getByRole("button", { name, exact: true });
  const town = id("town");
  const preview = id("preview");
  const panel = id("panel");
  const story = id("story");
  const garden = id("map").locator('[data-item="garden"]');
  const goal = id("goal-progress");
  const fox = id("map-pet-fox");
  const show = async (stage?: string) => {
    // Let viewers read an already-verified screen; never wait for readiness here.
    await kid.locator("img:visible").evaluateAll((images) =>
      Promise.all(images.map((image) => (image as HTMLImageElement).decode())));
    await setTimeout(1500);
    if (stage) await kid.screenshot({ path: info.outputPath(`kingdom-${stage}.png`) });
  };
  const openPanel = async (name: "sites" | "companions" | "colors" | "goal") => {
    await id(`dock-${name}`).click();
    await expect(panel).toHaveAttribute("data-panel", name);
  };
  const closePanel = async () => {
    await id("panel-close").click();
    await expect(panel).toHaveCount(0);
  };
  const showValley = async (stage: string) => {
    await expect(id("map")).toBeInViewport({ ratio: .99 });
    await expect(panel).toHaveCount(0);
    await expect(preview).toHaveCount(0);
    await show(stage);
  };
  const savedTown = async (amount: number) => {
    await expect(story).toHaveCount(0);
    await expect(id("balance")).toHaveText(`${amount} Dragon Embers`);
    await expect(id("map")).toHaveAttribute("data-color", "ocean");
    await expect(garden).toHaveAttribute("data-owned", "true");
    await expect(fox).toHaveAttribute("data-favorite", "true");
    await openPanel("colors");
    await expect(id("color-ocean")).toHaveAttribute("aria-pressed", "true");
    await openPanel("goal");
    await expect(goal.getByText("Castle", { exact: true })).toBeVisible();
    await expect(goal.getByRole("progressbar")).toHaveAttribute("value", String(amount));
    await expect(goal.getByRole("progressbar")).toHaveAttribute("max", "18");
  };

  await test.step("Inherit the valley and choose ocean colours", async () => {
    await expect(emberReadout(kid, 5)).toBeVisible();
    await id("open").click();
    await expect(story.getByRole("heading")).toHaveText("A valley in the mist");
    await show("01-introduction");
    await id("story-next").click();
    await expect(story.getByRole("heading")).toHaveText("Meet your dragon");
    await id("color-ocean").click();
    await expect(id("color-ocean")).toHaveAttribute("aria-pressed", "true");
    await show("02-ocean-colours");
    await id("story-next").click();
    await expect(story.getByRole("heading")).toHaveText("The old treasury");
    await expect(story.getByText(/5 Dragon Embers/)).toBeVisible();
    await show("03-inheritance");
    await id("story-next").click();
    await showValley("03a-first-valley");
  });

  await test.step("Restore the garden, favourite the fox and save toward the castle", async () => {
    await expect(fox).toHaveCount(0);
    await id("map-garden").click();
    await expect(preview.getByRole("heading")).toHaveText("Garden");
    await expect(preview.getByRole("definition")).toHaveText(["5 Dragon Embers", "0 Dragon Embers"]);
    await show("04-garden-preview");
    await id("confirm").click();
    await expect(preview).toHaveCount(0);
    await expect(garden).toHaveAttribute("data-owned", "true");
    await expect(id("balance")).toHaveText("0 Dragon Embers");
    await expect(fox).toBeVisible();
    await showValley("05-garden-restored");
    await openPanel("companions");
    await id("pet-fox").click();
    await expect(id("pet-fox")).toHaveAttribute("aria-pressed", "true");
    await expect(fox).toHaveAttribute("data-favorite", "true");
    await closePanel();
    await showValley("06-favourite-fox");
    await openPanel("sites");
    await id("item-castle").click();
    await expect(preview.getByRole("heading")).toHaveText("Castle");
    await expect(preview.getByText("You need 18 more Dragon Embers.")).toBeVisible();
    await expect(id("confirm")).toHaveCount(0);
    await id("set-goal").click();
    await expect(preview).toHaveCount(0);
    await expect(panel).toHaveCount(0);
    await savedTown(0);
    await show("07-castle-goal");
    await closePanel();
  });

  await test.step("Reload and confirm that the restoration, fox, colours and goal were saved", async () => {
    await kid.reload();
    await expect(emberReadout(kid, 0)).toBeVisible();
    await id("open").click();
    await savedTown(0);
    await closePanel();
    await showValley("08-restoration-after-reload");
    await id("close").click();
    await expect(town).toHaveCount(0);
  });

  await test.step("Resume a retry, finish the main lesson and see the committed reward", async () => {
    await button("Start main mission").click();
    const first = await visibleTask(kid);
    const total = Number(await kid.getByRole("progressbar").getAttribute("max"));
    expect(total).toBeGreaterThan(1);
    await show("09-main-lesson");
    await answer(kid, false);
    await button("Take a break").click();
    await expect(emberReadout(kid, 0)).toBeVisible();
    await button("Continue main mission").click();
    expect(await visibleTask(kid)).toBe(first);
    await answer(kid, false);
    for (let question = 1; question < total; question++) await answer(kid);
    await expect(emberReadout(kid, 10, "en", "runner.reward")).toBeVisible();
    await expect(emberReadout(kid, 10, "en", "runner.balance")).toBeVisible();
    await expect(id("result-goal")).toHaveText("Saving for Castle: 10 of 18 Dragon Embers.");
    await expect(button("Finish for today")).toBeVisible();
    await show("10-main-lesson-reward");
  });

  await test.step("Return to the kingdom with the new balance and stop", async () => {
    await id("open").click();
    await savedTown(10);
    await openPanel("companions");
    await expect(id("dragon-progress")).toContainText("Lessons finished: 1");
    await closePanel();
    await showValley("11-return-to-kingdom");
    await id("close").click();
    await button("Finish for today").click();
    await expect(emberReadout(kid, 10)).toBeVisible();
    await expect(button("Start main mission")).toHaveCount(0);
    await show("12-done-for-today");
  });
}
