import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { sideChooser, sideEmberPreview } from "../../shared/practiceSlotsProof";

function nextStart(kid: Page, slot: "main" | "side") {
  return kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith(`/missions/${slot}`));
}

function nextProgress(kid: Page, id: string) {
  return kid.waitForResponse((response) => response.url().endsWith(`/missions/${id}/progress`) && response.ok());
}

export async function proveSwitchingSavedSlots(kid: Page, info: TestInfo) {
  await kid.getByRole("button", { name: "English" }).click();
  const chooser = sideChooser(kid);
  const mainStart = kid.getByRole("button", { name: "Start main mission" });
  const breakButton = kid.getByRole("button", { name: "Take a break" });
  const task = kid.locator(".numeric-calculation");
  await expect(mainStart).toBeEnabled();
  await chooser.open.click();
  await expect(kid.getByRole("radio", { name: "Practise again" })).toHaveCount(0);
  await kid.getByRole("radio", { name: "One topic" }).check();
  await expect(chooser.start).toBeDisabled();
  await kid.getByLabel("Which topic?").selectOption("multiplication");
  const five = kid.getByRole("radio", { name: "5 minutes" });
  await expect(five).toBeChecked();
  await expect(sideEmberPreview(kid, 5)).toBeVisible();
  await chooser.ten.check();
  await expect(sideEmberPreview(kid, 5)).toBeVisible();
  await five.check();
  await expect(sideEmberPreview(kid, 5)).toBeVisible();
  await kid.screenshot({ path: info.outputPath("side-topic-choice.png"), fullPage: true });

  const startingSide = nextStart(kid, "side");
  await chooser.start.click();
  const startedSide = await startingSide;
  expect(startedSide.status()).toBe(201);
  const side = await startedSide.json();
  expect(startedSide.request().postDataJSON()).toEqual({
    practice_date: side.practice_date, latest_side_mission_id: null,
    selection: { mode: "topic", skill: "multiplication", minutes: 5 },
  });
  expect(side.blocks).toMatchObject([{ topic_id: "A2", exercise_ids: Array(6).fill(expect.any(String)) }]);
  await expect(task).toBeVisible();
  const sideTask = await task.getAttribute("aria-label");
  const helpRequest = kid.waitForResponse((response) => response.url().includes(`/missions/${side.mission_id}/`) &&
    response.url().endsWith("/help") && response.ok());
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  const helped = await (await helpRequest).json();
  expect(helped).toMatchObject({ kind: "hint" });
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  await breakButton.click();

  await expect(chooser.resume).toBeEnabled();
  const startingMain = nextStart(kid, "main");
  await mainStart.click();
  const startedMain = await startingMain;
  expect(startedMain.status()).toBe(201);
  const main = await startedMain.json();
  expect(startedMain.request().postDataJSON()).toEqual({ practice_date: side.practice_date });
  expect(main.mission_id).not.toBe(side.mission_id);
  await expect(task).toBeVisible();
  const mainTask = await task.getAttribute("aria-label");
  await expect(kid.getByText("Start with this fact.")).toHaveCount(0);
  await breakButton.click();
  await kid.reload();
  await expect(kid.getByRole("button", { name: "Continue main mission" })).toBeEnabled();
  await expect(chooser.resume).toBeEnabled();
  await expect(kid.getByText(/^Done for today!/)).toHaveCount(0);
  await kid.screenshot({ path: info.outputPath("both-missions-saved.png"), fullPage: true });

  const readingSide = nextProgress(kid, side.mission_id);
  await chooser.resume.click();
  expect(await (await readingSide).json()).toMatchObject({
    status: "started", prompt: { phase: 1, remaining: 6, assistance: "hint" },
  });
  await expect(task).toHaveAttribute("aria-label", sideTask ?? "");
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  await breakButton.click();
  const readingMain = nextProgress(kid, main.mission_id);
  await kid.getByRole("button", { name: "Continue main mission" }).click();
  expect(await (await readingMain).json()).toMatchObject({
    status: "started", prompt: { phase: 1, remaining: 12, assistance: null },
  });
  await expect(task).toHaveAttribute("aria-label", mainTask ?? "");
}
