import type { Page } from "@playwright/test";

import { expect } from "../../shared/browserProof";

export async function checkPollingRecovery(page: Page) {
  const history = "**/documents/practice-history?*";
  const summary = "**/documents/progress?*";
  const latest = page.getByRole("heading", { name: "Latest practice" }).locator("..");
  const progress = page.getByRole("region", { name: "Practice progress" });
  const celebration = progress.getByText(/Worth celebrating: 11/);
  await celebration.click();
  const evidence = progress.getByText(/11 of 12 exercises/);
  const retry = progress.getByRole("button", { name: "Progress unavailable. Try again" });
  let historyRequests = 0;
  let failHistory = true;
  await page.route(history, (route) => {
    historyRequests++;
    return failHistory ? route.fulfill({ json: null }) : route.continue();
  });
  await expect(latest.getByRole("button", { name: "Try again", exact: true })).toBeVisible();
  await expect(latest.getByRole("alert")).toBeVisible();
  await expect(latest.getByRole("definition")).toHaveText(["10", "1", "1"]);
  await expect(evidence).toBeVisible();
  failHistory = false;
  await expect(latest.getByRole("alert")).toHaveCount(0);

  await page.route(summary, (route) => route.fulfill({ json: null }));
  await expect(retry).toBeVisible();
  await expect(evidence).toBeVisible();
  await expect(latest.getByRole("definition")).toHaveText(["10", "1", "1"]);
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 500));
  await page.unroute(summary);
  const beforeRetry = historyRequests;
  const retried = page.waitForResponse((response) => response.url().includes("/documents/progress?"));
  await retry.click();
  expect((await retried).ok()).toBe(true);
  await expect.poll(async () => {
    await page.clock.runFor(1);
    return retry.count();
  }).toBe(0);
  expect(historyRequests).toBe(beforeRetry);
  await page.unroute(history);
  await page.clock.resume();
}
