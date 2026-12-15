import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";

import { expect, test } from "../../shared/browserProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);
const digest = "1c8d135511f984feb751c545bd3952fd80356ee5abc85eb9b957fd21b42ef763";

test("Ollama transcribes the written answer and red cross into parent review @F-027-ollama", async ({ page }, testInfo) => {
  test.setTimeout(300_000);
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  const image = await readFile(worksheet);
  expect(createHash("sha256").update(image).digest("hex")).toBe(digest);

  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "worksheet.png", mimeType: "image/png", buffer: image,
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();

  const review = page.locator(".worksheet-photo");
  await expect(review.getByRole("progressbar")).toBeVisible();
  await review.screenshot({ path: testInfo.outputPath("ollama-worksheet-progress.png") });
  const outcome = review.getByRole("heading", { name: "Review the extracted calculation" })
    .or(review.getByText("This draft is no longer available.", { exact: false }));
  await expect(outcome).toBeVisible({ timeout: 280_000 });
  await expect(review.getByRole("status")).toContainText("Worksheet ready for review");
  await expect(review.getByRole("progressbar")).toHaveCount(0);
  await expect(review.getByText("47 + 28 = 65", { exact: true })).toBeVisible();
  await expect(review.getByText("Marked incorrect on the worksheet.", { exact: true })).toBeVisible();
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toBeEnabled();
  await review.screenshot({ path: testInfo.outputPath("ollama-worksheet-review.png") });
});
