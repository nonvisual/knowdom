import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { pairTablet } from "../../shared/pairTabletProof";

async function answer(kid: Page, correct: boolean) {
  const task = await kid.locator(".numeric-calculation").getAttribute("aria-label");
  const parts = task?.match(/^(\d+) ([·:]) (\d+)$/);
  if (!parts) throw new Error("Expected a multiplication or division prompt");
  const [, left, sign, right] = parts;
  const value = sign === "·" ? Number(left) * Number(right) : Number(left) / Number(right);
  await kid.getByLabel("Your answer", { exact: true }).fill(String(correct ? value : 0));
  if (sign === ":") {
    await expect(kid.locator(".numeric-runner input")).toHaveCount(1);
    await expect(kid.locator(".numeric-runner")).not.toContainText(/remainder/i);
  }
  await kid.getByRole("button", { name: "Check answer" }).click();
  await expect(kid.getByText(correct ? /Correct!/ : /Try once more|The answer is:/)).toBeVisible();
  if (sign === ":") await expect(kid.locator(".numeric-runner")).not.toContainText(/R\s*0/);
  await kid.getByRole("button", { name: "Continue", exact: true }).click();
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
  const saved = kid.waitForResponse((response) => response.url().endsWith("/kid/missions"));
  await start.click();
  const response = await saved;
  expect(response.request().postDataJSON()).toEqual({ mission_type: "daily" });
  expect(await response.json()).toMatchObject({ source_receipt_id: null, status: "started" });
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
  await answer(kid, true);
  await expect(task).toHaveAttribute("aria-label", /^\d+ : \d+$/);
  await kid.screenshot({ path: info.outputPath("daily-division.png"), fullPage: true });
  await answer(kid, false);
  await answer(kid, false);
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  for (let step = 2; step < 12; step++) await answer(kid, true);
  const done = kid.getByText(/Done for today!/);
  await expect(done).toBeVisible();
  await kid.getByRole("button", { name: "Back to the kingdom" }).click();
  await kid.reload();
  await expect(done).toBeVisible();
  await expect(start).toHaveCount(0);
  await kid.screenshot({ path: info.outputPath("daily-done.png") });
  await page.bringToFront();
  await page.getByRole("button", { name: "Dashboard" }).click();
  const result = page.getByRole("region", { name: "Last completed daily lesson" });
  await expect(result.getByRole("definition")).toHaveText(["9", "1", "2"]);
  await result.screenshot({ path: info.outputPath("daily-result.png") });
}
