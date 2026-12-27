import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { expect, type Page, type TestInfo } from "@playwright/test";

const worksheet = new URL("../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);
const digest = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763";

export async function reviewLocalWorksheet(page: Page, testInfo: TestInfo) {
  const image = await readFile(worksheet);
  expect(createHash("sha256").update(image).digest("hex")).toBe(digest);
  const choose = page.getByLabel("Take or choose a worksheet photo");
  const file = { name: "worksheet.png", mimeType: "image/png", buffer: image };
  await choose.setInputFiles(file);
  const preview = page.getByRole("img", { name: "Worksheet photo to approve" });
  await expect(preview).toBeVisible();
  await preview.screenshot({ path: testInfo.outputPath("worksheet-preview.png") });
  await page.getByRole("button", { name: "Retake photo" }).click();
  await expect(preview).toHaveCount(0);
  await choose.setInputFiles(file);
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();

  const review = page.locator(".worksheet-photo");
  await expect(review.getByRole("progressbar")).toBeVisible();
  await review.screenshot({ path: testInfo.outputPath("ollama-worksheet-progress.png") });
  const answers = review.getByRole("button", { name: "Review individual answers" });
  const outcome = answers
    .or(review.getByText("We couldn’t read the worksheet.", { exact: false }));
  await expect(outcome).toBeVisible({ timeout: 280_000 });
  await expect(review.getByRole("status")).toContainText("Worksheet ready for review");
  await answers.click();
  await expect(review.getByRole("progressbar")).toHaveCount(0);
  await expect(review.getByText("47 + 28 = 65", { exact: true })).toBeVisible();
  await expect(review.getByText("Marked incorrect on the worksheet.", { exact: true })).toBeVisible();
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toBeEnabled();
  await review.screenshot({ path: testInfo.outputPath("ollama-worksheet-review.png") });
}
