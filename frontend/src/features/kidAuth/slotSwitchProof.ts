import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { answer } from "../../shared/curriculumAnswerProof";
import { emberReadout, sideChooser, sideEmberPreview } from "../../shared/practiceSlotsProof";

function nextStart(kid: Page, slot: "main" | "side") {
  return kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith(`/missions/${slot}`));
}

function nextProgress(kid: Page, id: string) {
  return kid.waitForResponse((response) => response.url().endsWith(`/missions/${id}/progress`) && response.ok());
}

export async function proveSwitchingSavedSlots(parent: Page, kid: Page, info: TestInfo) {
  await kid.getByRole("button", { name: "English" }).click();
  const chooser = sideChooser(kid);
  const mainStart = kid.getByRole("button", { name: "Start main mission" });
  const breakButton = kid.getByRole("button", { name: "Take a break" });
  const task = kid.locator(".numeric-calculation");
  await expect(mainStart).toBeEnabled();
  await chooser.open.click();
  await expect(chooser.again).toHaveCount(0);
  await expect(chooser.familiar).toHaveCount(0);
  await expect(chooser.mix).toBeChecked();
  await expect(kid.getByRole("combobox")).toHaveCount(0);
  const five = kid.getByRole("radio", { name: "5 minutes" });
  await expect(five).toBeChecked();
  await expect(sideEmberPreview(kid, 5)).toBeVisible();
  await chooser.ten.check();
  await expect(sideEmberPreview(kid, 5)).toBeVisible();
  await five.check();
  await expect(sideEmberPreview(kid, 5)).toBeVisible();
  await kid.screenshot({ path: info.outputPath("side-first-choice-en.png"), fullPage: true });

  const startingSide = nextStart(kid, "side");
  await chooser.start.click();
  const startedSide = await startingSide;
  expect(startedSide.status()).toBe(201);
  const side = await startedSide.json();
  expect(startedSide.request().postDataJSON()).toEqual({
    practice_date: side.practice_date, latest_side_mission_id: null,
    selection: { mode: "mixed", minutes: 5 },
  });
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
  let latest = await answer(kid);
  for (let index = 1; index < 6; index++) latest = await answer(kid);
  await expect(emberReadout(kid, 5, "en", "runner.reward")).toBeVisible();
  await kid.getByRole("button", { name: "Back to the kingdom" }).click();
  await proveFamiliarAdventure(parent, kid, info, side.mission_id, latest.skill);

  const readingMain = nextProgress(kid, main.mission_id);
  await kid.getByRole("button", { name: "Continue main mission" }).click();
  expect(await (await readingMain).json()).toMatchObject({
    status: "started", prompt: { phase: 1, remaining: 12, assistance: null },
  });
  await expect(task).toHaveAttribute("aria-label", mainTask ?? "");
}


async function proveFamiliarAdventure(
  parent: Page, kid: Page, info: TestInfo, predecessor: string, skill: Awaited<ReturnType<typeof answer>>["skill"],
) {
  const en = sideChooser(kid);
  const de = sideChooser(kid, "de");
  await en.open.click();
  await expect(en.again).toBeEnabled();
  await en.familiar.check();
  await expect(kid.getByText("Try new questions like ones you solved on your own.")).toBeVisible();
  await expect(kid.getByRole("combobox")).toHaveCount(0);
  await expect(kid.getByRole("radio")).toHaveCount(5); // Three purposes and two lengths.
  await kid.screenshot({ path: info.outputPath("side-familiar-en.png"), fullPage: true });
  await kid.getByRole("button", { name: "Deutsch" }).click();
  await expect(de.again).toBeEnabled();
  await expect(de.familiar).toBeChecked();
  await expect(kid.getByText("Probier neue Aufgaben wie die, die du allein gelöst hast.")).toBeVisible();
  await de.ten.check();
  await expect(sideEmberPreview(kid, 3, "de")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("side-familiar-de.png"), fullPage: true });
  const starting = nextStart(kid, "side");
  await de.start.click();
  const response = await starting;
  expect(response.status()).toBe(201);
  expect(response.request().postDataJSON()).toEqual({
    practice_date: expect.any(String), latest_side_mission_id: predecessor, selection: { mode: "familiar", minutes: 10 },
  });
  await kid.getByRole("button", { name: "English" }).click();
  for (let index = 0; index < 12; index++) expect((await answer(kid)).skill).toBe(skill);
  await expect(emberReadout(kid, 3, "en", "runner.reward")).toBeVisible();
  await kid.getByRole("button", { name: "Back to the kingdom" }).click();
  await parent.getByRole("button", { name: "Practice history" }).click();
  await expect(parent.getByText(/^.+ · 10 minutes$/)).toBeVisible();
  await parent.screenshot({ path: info.outputPath("side-history-en.png"), fullPage: true });
  await parent.getByRole("button", { name: "Settings" }).click();
  await parent.getByRole("button", { name: "Deutsch" }).click();
  await parent.getByRole("button", { name: "Übungsverlauf" }).click();
  await expect(parent.getByText(/^.+ · 10 Minuten$/)).toBeVisible();
  await parent.screenshot({ path: info.outputPath("side-history-de.png"), fullPage: true });
}
