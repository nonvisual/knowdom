import { rename, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import type { Page, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { answer, visibleTask } from "../../shared/curriculumAnswerProof";
import { emberReadout } from "../../shared/practiceSlotsProof";

function firstWeek(kid: Page, pin: string, info: TestInfo, cache: string) {
  const id = (name: string) => kid.getByTestId(`kingdom-${name}`);
  const action = (name: string) => kid.getByTestId(`valley-${name}`);
  const button = (name: string) => kid.getByRole("button", { name, exact: true });
  const preview = id("preview");
  const result = kid.locator(".mission-completion");
  const newWork = kid.getByTestId("valley.new");
  const show = async (stage: string) => {
    await kid.mouse.move(0, 0);
    await kid.locator("img:visible").evaluateAll((images) =>
      Promise.all(images.map((image) => (image as HTMLImageElement).decode())));
    expect(await kid.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    const fullPage = !(await id("town").isVisible());
    await kid.screenshot({ path: info.outputPath(`runner-valley-real-${stage}.png`), fullPage });
  };
  const open = async () => { await id("open").click(); await expect(id("town")).toBeVisible(); };
  const site = async (name: string) => {
    await id(`map-${name}`).click();
    await expect(preview).toHaveAttribute("data-site", name);
  };
  const restore = async (name: string) => {
    await site(name);
    await id("confirm").click();
    await expect(id(`map-${name}`)).toHaveAttribute("data-owned", "true");
    await expect(preview).toHaveAttribute("data-site", name);
  };
  const back = async () => { await id("cancel").click(); await expect(preview).toHaveCount(0); };
  const close = async () => { await id("close").click(); await expect(id("town")).toHaveCount(0); };
  const finish = async () => { await button("Finish for today").click(); await expect(result).toHaveCount(0); };
  const day = async (offset: number) => {
    // Finishing refreshes the protected practice home and treasury. Let them
    // settle, then confirm the tablet locked before expiring its session.
    await expect(button("Check for practice")).toBeEnabled();
    const [locked] = await Promise.all([
      kid.waitForResponse((response) =>
        response.request().method() === "POST" && response.url().endsWith("/api/v1/kid/lock")),
      button("Lock tablet").click(),
    ]);
    expect(locked.status()).toBe(204);
    await expect(button("My profile")).toBeVisible();
    const marker = join(cache, "valley-practice-day");
    const next = join(cache, "valley-next-day");
    await writeFile(next, String(offset));
    await rename(next, marker);
    await kid.reload();
    await button("My profile").click();
    await kid.getByLabel("Four-digit PIN").fill(pin);
    await button("Unlock").click();
    await expect(button("Start main mission")).toBeEnabled();
  };
  const lesson = async (chapter: number, difficult = false) => {
    await button("Start main mission").click();
    const first = await visibleTask(kid);
    const total = Number(await kid.getByRole("progressbar").getAttribute("max"));
    let remaining = total;
    expect(total).toBeGreaterThan(1);
    if (difficult) {
      await answer(kid, false);
      await button("Take a break").click();
      await expect(kid.getByTestId("valley-home-forecast")).toContainText("Berries to pick");
      await button("Continue main mission").click();
      expect(await visibleTask(kid)).toBe(first);
      await answer(kid, false);
      remaining--;
    }
    for (let question = 0; question < remaining; question++) await answer(kid);
    await expect(id("progress")).toContainText(`Valley chapter ${chapter}`);
    await expect(button("Finish for today")).toBeVisible();
  };
  return { id, action, button, preview, newWork, show, open, site, restore, back, close, finish, day, lesson };
}

export async function showKingdomAndLesson(kid: Page, pin: string, info: TestInfo) {
  const cache = process.env.KNOWDOM_E2E_CACHE;
  if (!cache) throw new Error("Missing isolated browser clock directory");
  info.annotations.push({
    type: "Evidence boundary",
    description: "Real browser, FastAPI, PostgreSQL, grading, wallet and saved valley. Synthetic child and Berlin dates; no learner observation.",
  });
  kid.setDefaultTimeout(10_000);
  await kid.emulateMedia({ reducedMotion: "reduce" });
  const proof = firstWeek(kid, pin, info, cache);
  try {
    await arrival(proof);
    await firstLesson(kid, proof);
    await secondLesson(kid, proof);
    await thirdLesson(kid, proof);
    await fifthLesson(kid, proof);
    await dragonVisit(proof);
  } finally {
    await rm(join(cache, "valley-practice-day"), { force: true });
  }
}

type Week = ReturnType<typeof firstWeek>;

async function arrival({ id, action, open, restore, site, back, close, show }: Week) {
  await test.step("Inherit a garden and inspect an empty nest", async () => {
    await id("open").page().setViewportSize({ width: 390, height: 844 });
    await open();
    await expect(id("story")).toContainText("A valley in the mist");
    await id("story-next").click();
    await id("color-ocean").click();
    await expect(id("color-ocean")).toHaveAttribute("aria-pressed", "true");
    await id("story-next").click();
    await expect(id("story")).toContainText("5 Dragon Embers");
    await id("story-next").click();
    await expect(id("map-nest").locator("img")).toHaveAttribute("src", /nest-before/);
    await show("untouched");
    await site("garden");
    await expect(id("preview").locator(".town-preview-art img")).toHaveAttribute("src", /garden-before/);
    await show("inspect-garden");
    await id("town").page().keyboard.press("Escape");
    await expect(id("preview")).toHaveCount(0);
    await expect(id("balance")).toHaveText("5 Dragon Embers");
    await restore("garden");
    await expect(id("map-garden").locator("img").first()).toHaveAttribute("src", /garden-after/);
    await expect(id("preview")).not.toContainText("Choose a finish");
    await expect(id("preview")).not.toContainText("Festival");
    await show("repaired-garden");
    await expect(id("balance")).toHaveText("0 Dragon Embers");
    await expect(id("map-pet-fox")).toHaveCount(0);
    await action("plant-berries").click();
    await expect(action("plant-berries")).toHaveCount(0);
    await back();
    await expect(id("map-nest").locator("img")).toHaveAttribute("src", /nest-before/);
    await site("nest");
    await expect(action("welcome")).toHaveCount(0);
    await expect(action("search-dragon")).toHaveCount(0);
    await show("empty-nest");
    await back();
    await replayStory(id);
    await close();
  });
}

async function firstLesson(kid: Page, { id, action, newWork, restore, back, close, show, finish, lesson }: Week) {
  await test.step("Complete a difficult lesson, harvest and start three independent jobs", async () => {
    await lesson(1, true);
    await expect(emberReadout(kid, 10, "en", "runner.reward")).toBeVisible();
    await expect(newWork).toContainText("Berries to pick");
    await newWork.getByRole("button", { name: /Berries/ }).click();
    await action("harvest-berries").click();
    await expect(action("basket")).toContainText("Berries: 1");
    await action("plant-berries").click();
    await action("search-fox").click();
    await expect(id("map-pet-fox")).toHaveCount(0);
    await back();
    await restore("lab");
    await action("research-luminous_plants").click();
    await expect(id("preview")).toContainText("after 2 lessons");
    await back();
    await expect(id("balance")).toHaveText("0 Dragon Embers");
    await show("three-active-jobs");
    await close();
    await finish();
    const forecast = kid.getByTestId("valley-home-forecast");
    await expect(forecast).toContainText("Berries");
    await expect(forecast).toContainText("Fox");
    await expect(forecast).not.toContainText("Glow plants");
  });
}

async function secondLesson(kid: Page, { id, action, newWork, open, site, back, close, finish, day, lesson, show }: Week) {
  await test.step("Collect the ranger, take a break and name the fox after reloading", async () => {
    await day(1);
    await expect(kid.getByTestId("valley-home-forecast")).toContainText("Tracks found: Fox");
    await lesson(2);
    await expect(newWork).toContainText("Berries to pick");
    await expect(newWork).toContainText("Tracks found: Fox");
    await expect(kid.getByTestId("valley.forecast")).toContainText("Glow plants");
    await newWork.getByRole("button", { name: /Fox/ }).click();
    await action("collect-fox").click();
    await expect(action("naming")).toBeVisible();
    await back();
    await close();
    await finish();
    await kid.reload();
    await open();
    await expect(id("map-garden")).toHaveAccessibleName(/Meet/);
    await site("garden");
    await expect(action("welcome")).toBeDisabled();
    await action("name-clover").click();
    for (const [width, height] of [[390, 844], [1024, 800]]) {
      await kid.setViewportSize({ width, height });
      await showScrolledWelcome(kid, width, show);
    }
    await action("welcome").click();
    await action("harvest-berries").click();
    await action("feed-fox-berries").click();
    await expect(action("growth")).toContainText("1 of 25");
    await action("buy_toy-fox-ball").click();
    await expect(id("preview")).toContainText("Toy: Cloth ball");
    await action("play-fox").click();
    await expect(action("care-fox").getByRole("status")).toHaveText("That was fun!");
    await expect(id("map-pet-fox")).toHaveAttribute("data-favorite", "true");
    await action("plant-berries").click();
    await expect(action("plant-berries")).toHaveCount(0);
    await back();
    await id("dock-sites").click();
    await kid.getByTestId("campaign-category-studies").click();
    await kid.getByTestId("campaign-goal-luminous_plants").click();
    await action("wish-luminous_plants").click();
    await expect(kid.getByTestId("campaign-wish")).toBeVisible();
    await close();
  });
}

async function replayStory(id: Week["id"]) {
  await id("dock-colors").click();
  await id("story-replay").click();
  await id("story-next").click();
  await id("story-next").click();
  await expect(id("story")).toContainText("The old treasury holds your Embers");
  await id("story-next").click();
}

async function dragonVisit({ id, action, open, site, restore, back, close, finish, day, lesson, show }: Week) {
  await test.step("Repair the nest, wait a lesson for the ranger and hatch the egg", async () => {
    await close();
    await day(5);
    await lesson(6);
    await open();
    await site("ranger_lodge");
    await action("collect-fox").click();
    await back();
    await id("town").page().setViewportSize({ width: 390, height: 844 });
    await restore("nest");
    const nest = id("map-nest").locator("img");
    await expect(nest).toHaveAttribute("src", /\/nest-after/);
    await expect(action("search-dragon")).toBeVisible();
    await show("nest-repaired");
    await action("search-dragon").click();
    await expect(action("search-dragon")).toHaveCount(0);
    await expect(id("preview")).toContainText("The ranger is on the trail.");
    await expect(id("preview")).toContainText("after 1 lesson");
    await expect(action("welcome")).toHaveCount(0);
    await expect(nest).toHaveAttribute("src", /\/nest-after/);
    await show("ranger-away");
    await close();
    await finish();
    await day(6);
    await lesson(7);
    await open();
    await site("nest");
    await expect(nest).toHaveAttribute("src", /\/nest-after/);
    await expect(action("collect-dragon")).toBeVisible();
    await show("ranger-ready");
    await action("collect-dragon").click();
    await expect(nest).toHaveAttribute("src", /egg-nest-after/);
    await back();
    await show("egg-arrived");
    await replayStory(id);
    await site("nest");
    await expect(action("welcome")).toBeDisabled();
    await action("name-spark").click();
    await show("egg-welcome");
    await action("welcome").click();
    await expect(action("care-dragon")).toBeVisible();
    await expect(nest).toHaveAttribute("src", /\/nest-after/);
    await expect(id("map-pet-dragon")).toHaveAttribute("data-favorite", "true");
    await back();
    await show("hatched");
    await site("garden");
    await action("companion-fox").click();
    await expect(id("map-pet-fox")).toHaveAttribute("data-favorite", "true");
    await back();
    await site("nest");
    await action("companion-dragon").click();
    await expect(id("map-pet-dragon")).toHaveAttribute("data-favorite", "true");
    await close();
    await finish();
  });
}

async function showScrolledWelcome(kid: Page, width: number, show: Week["show"]) {
  const body = kid.getByTestId("valley-preview-body");
  const back = kid.getByTestId("kingdom-cancel");
  const heading = kid.getByRole("heading", { name: "Garden", exact: true });
  const room = await body.evaluate((element) => {
    const dialog = element.closest("dialog")!;
    const header = dialog.querySelector("header")!;
    const before = header.getBoundingClientRect().top;
    element.scrollTop = element.scrollHeight;
    return {
      before, after: header.getBoundingClientRect().top, bodyScroll: element.scrollTop, dialogScroll: dialog.scrollTop,
      closeBottom: header.querySelector("button")!.getBoundingClientRect().bottom,
      bodyTop: element.getBoundingClientRect().top,
    };
  });
  expect(room.bodyScroll).toBeGreaterThan(0);
  expect(room.dialogScroll).toBe(0);
  expect(room.after).toBeCloseTo(room.before);
  expect(room.closeBottom).toBeLessThan(room.bodyTop);
  await expect(heading).toBeInViewport();
  await expect(kid.getByTestId("valley-welcome")).toBeInViewport({ ratio: 1 });
  await back.click({ trial: true });
  await show(`fox-welcome-${width}`);
}

async function thirdLesson(kid: Page, { id, action, newWork, site, restore, back, close, finish, day, lesson, show }: Week) {
  await test.step("Use the discovery, upgrade the garden, and send an outing", async () => {
    await day(2);
    await lesson(3);
    await expect(newWork.getByRole("button", { name: /Glow plants/ })).toBeVisible();
    await newWork.locator("summary").click();
    await expect(newWork.getByRole("button", { name: /Berries/ })).toBeVisible();
    await newWork.locator("summary").click();
    await kid.getByRole("button", { name: "Deutsch", exact: true }).click();
    await expect(newWork).toContainText("Leuchtpflanzen");
    for (const [width, height] of [[390, 844], [1024, 800]]) {
      await kid.setViewportSize({ width, height });
      await show(`de-result-${width}`);
    }
    await kid.getByRole("button", { name: "English", exact: true }).click();
    await newWork.getByRole("button", { name: /Glow plants/ }).click();
    const lab = id("preview").locator('[data-station="lab"]');
    await expect(lab.getByRole("status")).toContainText("You discovered: Glow plants");
    await expect(id("preview")).toContainText("Unlocks glow seeds");
    await action("research-invention").click();
    await expect(lab.getByRole("status")).toContainText("Finish 1 more lesson");
    await back();
    await site("garden");
    await action("harvest-berries").click();
    await action("plant-luminous").click();
    await action("style").locator("summary").click();
    await action("preview-upgrade").click();
    await action("upgrade-garden").click();
    await expect(id("map-garden")).toHaveAttribute("data-level", "2");
    await back();
    await restore("ranger_lodge");
    await action("outing-fox-leaf").click();
    await expect(id("preview")).toContainText("The ranger is on the trail.");
    await back();
    await close();
    await finish();
  });
}

async function fifthLesson(kid: Page, proof: Week) {
  const { id, action, newWork, open, site, restore, back, close, finish, day, lesson, show } = proof;
  await test.step("Use invention first, then combine the fifth lesson with the earlier keepsake", async () => {
    await day(3);
    await lesson(4);
    await expect(newWork).toContainText("Inventions");
    await expect(newWork).toContainText("golden leaf");
    await open();
    await site("lab");
    await expect(id("preview").locator('[data-station="lab"]').getByRole("status")).toContainText("Both ideas are ready");
    await expect(id("preview").getByRole("button", { name: /Start research/ })).toHaveCount(0);
    await back();
    await restore("workshop");
    await action("buy_toy-fox-enchanted").click();
    await expect(action("buy_toy-fox-enchanted")).toHaveCount(0);
    await back();
    await close();
    await finish();

    await day(4);
    await lesson(5);
    await expect(newWork).toContainText("Glow plants to pick");
    await expect(newWork).not.toContainText("golden leaf");
    await expect(kid.getByTestId("valley.waiting")).toContainText("golden leaf");
    await newWork.getByRole("button", { name: /Glow plants/ }).click();
    await action("harvest-luminous").click();
    await expect(action("basket").first()).toContainText("Glow plants: 1");
    await action("plant-berries").click();
    await action("play-fox").click();
    await expect(action("care-fox").getByRole("status")).toHaveText("That was fun!");
    await back();
    await site("workshop");
    await action("light-garden").click();
    await expect(action("light-garden")).toHaveCount(0);
    await id("preview").getByRole("combobox").selectOption("garden");
    await action("style").locator("summary").click();
    await action("finish-preview-starlight").click();
    await action("buy_finish-garden-starlight").click();
    await expect(id("map-garden")).toHaveAttribute("data-finish", "starlight");
    await expect(id("map-garden")).toHaveAttribute("data-level", "2");
    await back();
    await site("ranger_lodge");
    await action("collect-fox").click();
    await expect(id("preview")).toContainText("golden leaf × 1");
    await action("outing-fox-leaf").click();
    await back();
    await restore("bridge");
    await back();
    await restore("mill");
    await action("make_treat-treat").click();
    await expect(action("basket")).toContainText("Treats: 1");
    await back();
    await site("garden");
    await action("feed-fox-treat").click();
    await expect(action("growth")).toContainText("3 of 25");
    await expect(id("map-pet-fox").locator("img")).toHaveAttribute("data-growth", "3");
    await back();
    await close();
    await kid.getByRole("button", { name: "Deutsch", exact: true }).click();
    await open();
    for (const [width, height] of [[390, 844], [1024, 800]]) {
      await kid.setViewportSize({ width, height });
      await expectMapDetailsClear(kid);
      await kid.mouse.move(0, 0);
      await show(`de-map-${width}`);
    }
    await close();
    await kid.getByRole("button", { name: "English", exact: true }).click();
    await finish();
    await kid.reload();
    await open();
    await expect(id("map-garden")).toHaveAttribute("data-finish", "starlight");
    await expect(id("map-pet-fox")).toHaveAttribute("data-favorite", "true");
  });
}

async function expectMapDetailsClear(kid: Page) {
  const map = kid.getByTestId("kingdom-map");
  await expect(map.locator(".garden-lamps")).toBeVisible();
  await expect(map.locator(".scene-beds [data-ripe=false]")).toBeVisible();
  await expect(map.locator('[data-event="keepsake"]')).toBeVisible();
  const labels = await map.locator(".kingdom-site:has([data-event]), .garden-lamps").all();
  expect(labels.length).toBeGreaterThan(2);
  const header = await kid.locator(".town-header").boundingBox();
  const dock = await kid.locator(".town-dock").boundingBox();
  for (const label of labels) {
    await expect(label).toBeInViewport({ ratio: 1 });
    const box = await label.boundingBox();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(kid.viewportSize()!.width);
    expect(box!.y).toBeGreaterThan(header!.y + header!.height);
    expect(box!.y + box!.height).toBeLessThan(dock!.y);
  }
}
