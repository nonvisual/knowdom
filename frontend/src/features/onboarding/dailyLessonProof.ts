import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { pairTablet } from "../../shared/pairTabletProof";

async function answer(kid: Page, correct: boolean) {
  const task = await kid.locator(".numeric-calculation").getAttribute("aria-label");
  const parts = task?.match(/^(\d+) ([·:]) (\d+)$/);
  if (!parts) throw new Error("Expected a multiplication or division prompt");
  const [, left, sign, right] = parts;
  const a = Number(left);
  const b = Number(right);
  const value = sign === "·" ? a * b : a / b;
  await kid.getByLabel("Your answer", { exact: true }).fill(String(correct ? value : 0));
  if (sign === ":") {
    await expect(kid.locator(".numeric-runner input")).toHaveCount(1);
    await expect(kid.locator(".numeric-runner")).not.toContainText(/remainder/i);
  }
  await kid.getByRole("button", { name: "Check answer" }).click();
  await expect(kid.getByText(correct ? /Correct!/ : /Try once more|The answer is:/)).toBeVisible();
  if (sign === ":") await expect(kid.locator(".numeric-runner")).not.toContainText(/R\s*0/);
  await kid.getByRole("button", { name: "Continue", exact: true }).click();
  return {
    fact: [sign === "·" ? a : value, b].sort((x, y) => x - y).join("×"),
    division: sign === ":",
  };
}

function nextStart(kid: Page) {
  return kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/kid/missions"));
}

async function recoverExtraStart(kid: Page, dailyId: string) {
  let committed: unknown;
  // The actual server commits. Only the first browser response is made unusable.
  await kid.route("**/kid/missions", async (route) => {
    const response = await route.fetch();
    committed = await response.json();
    await route.fulfill({ response, json: null });
  }, { times: 1 });
  const again = kid.getByRole("button", { name: "Another round", exact: true });
  const first = nextStart(kid);
  await again.click();
  const created = await first;
  expect(created.status()).toBe(201);
  expect(created.request().postDataJSON()).toEqual({ mission_type: "extra", after_mission_id: dailyId });
  expect(committed).toMatchObject({ sequence: 2, status: "started", source_receipt_id: null });
  await expect(kid.getByRole("alert")).toBeVisible();
  const replay = nextStart(kid);
  await again.click();
  const saved = await replay;
  expect(saved.status()).toBe(200);
  expect(saved.request().headers()["idempotency-key"]).toBe(created.request().headers()["idempotency-key"]);
  expect(await saved.json()).toEqual(committed);
}

async function proveExtraRound(kid: Page, dailyId: string, dailyFacts: string[], info: TestInfo) {
  const again = kid.getByRole("button", { name: "Another round", exact: true });
  const done = kid.getByText(/Done for today!/);
  const task = kid.locator(".numeric-calculation");
  await recoverExtraStart(kid, dailyId);
  await expect(task).toBeVisible();
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  const first = await task.getAttribute("aria-label");
  await answer(kid, false);
  await kid.getByRole("button", { name: "Take a break" }).click();
  await kid.reload();
  await expect(done).toBeVisible();
  await expect(again).toHaveCount(0);
  await expect(kid.getByText("Practice saved. Exercises: 12")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("extra-paused.png") });
  const restored = kid.waitForResponse((response) => response.url().endsWith("/progress"));
  await kid.getByRole("button", { name: "Continue practice" }).click();
  expect(await (await restored).json()).toMatchObject({ prompt: { phase: 2, assistance: "hint" } });
  await expect(task).toHaveAttribute("aria-label", first ?? "");
  await expect(kid.getByLabel("Your answer", { exact: true })).toHaveValue("");
  const extraFacts = [(await answer(kid, true)).fact];
  for (let step = 1; step < 12; step++) extraFacts.push((await answer(kid, true)).fact);
  expect(new Set(extraFacts).size).toBe(12);
  expect(extraFacts.filter((fact) => dailyFacts.includes(fact))).toEqual([]);
  await expect(done).toBeVisible();
  await expect(again).toBeEnabled();
  await kid.screenshot({ path: info.outputPath("extra-complete.png") });
}

async function checkParentResult(page: Page, info: TestInfo) {
  await page.bringToFront();
  await page.getByRole("button", { name: "Dashboard" }).click();
  const result = page.getByRole("region", { name: "Last completed daily lesson" });
  await expect(result.getByRole("definition")).toHaveText(["9", "1", "2"]);
  await result.screenshot({ path: info.outputPath("daily-result.png") });
  await page.getByRole("button", { name: /All sessions/ }).click();
  const sessions = page.getByRole("button", { name: /12 of 12 exercises completed/ });
  await expect(sessions).toHaveCount(2);
  await sessions.first().click();
  await expect(sessions.first().locator("..").getByRole("definition")).toHaveText(["11", "0", "1", "0"]);
  await page.screenshot({ path: info.outputPath("extra-parent-history.png"), fullPage: true });
}

export async function proveDailyLesson(page: Page, info: TestInfo) {
  const { kid } = await pairTablet(page);
  await kid.setViewportSize({ width: 820, height: 900 });
  await kid.emulateMedia({ reducedMotion: "reduce" });
  const attempts: string[] = [];
  kid.on("request", (request) => {
    if (request.url().endsWith("/attempts")) attempts.push(request.url());
  });
  const start = kid.getByRole("button", { name: "Start today’s practice" });
  const again = kid.getByRole("button", { name: "Another round", exact: true });
  await expect(again).toHaveCount(0);
  const saved = nextStart(kid);
  await start.click();
  const response = await saved;
  expect(response.request().postDataJSON()).toEqual({ mission_type: "daily" });
  const dailyMission = await response.json();
  expect(dailyMission).toMatchObject({
    mission_id: expect.any(String), source_receipt_id: null, status: "started", sequence: 1,
  });
  const task = kid.locator(".numeric-calculation");
  const first = await task.getAttribute("aria-label");
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  await expect(kid.getByText(/^\d+ · \d+ = \d+$/)).toHaveCount(1);
  await kid.getByRole("button", { name: "Show me an example" }).click();
  await expect(kid.getByText(/^\d+ · \d+ = \d+$/)).toHaveCount(3);
  expect(attempts).toHaveLength(0);
  await kid.screenshot({ path: info.outputPath("daily-guidance.png"), fullPage: true });
  await kid.getByRole("button", { name: "Take a break" }).click();
  await kid.reload();
  await kid.getByRole("button", { name: "Continue practice" }).click();
  await expect(task).toHaveAttribute("aria-label", first ?? "");
  await expect(kid.getByRole("button", { name: "Show me an example" })).toBeEnabled();
  const dailyExercises = [await answer(kid, true)];
  await answer(kid, false);
  dailyExercises.push(await answer(kid, false));
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  for (let step = 2; step < 12; step++) dailyExercises.push(await answer(kid, true));
  expect(dailyExercises.filter(({ division }) => division)).toHaveLength(6);
  const done = kid.getByText(/Done for today!/);
  await expect(done).toBeVisible();
  await expect(again).toBeEnabled();
  await kid.getByRole("button", { name: "Deutsch" }).click();
  await expect(kid.getByRole("button", { name: "Noch eine Runde" })).toBeEnabled();
  await kid.screenshot({ path: info.outputPath("daily-complete.png") });
  await kid.getByRole("button", { name: "English" }).click();
  await kid.getByRole("button", { name: "Back to the kingdom" }).click();
  await kid.reload();
  await expect(done).toBeVisible();
  await expect(start).toHaveCount(0);
  await expect(again).toBeEnabled();
  await kid.screenshot({ path: info.outputPath("daily-done.png") });
  await proveExtraRound(kid, dailyMission.mission_id, dailyExercises.map(({ fact }) => fact), info);
  await checkParentResult(page, info);
  await kid.bringToFront();
  const next = nextStart(kid);
  await again.click();
  expect(await (await next).json()).toMatchObject({ sequence: 3, source_receipt_id: null, status: "started" });
  await expect(task).toBeVisible();
}
