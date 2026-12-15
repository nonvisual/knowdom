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

  const choose = page.getByLabel("Take or choose a worksheet photo");
  const attest = page.getByRole("checkbox", { name: /whole page is visible and legible/ });
  const approve = page.getByRole("button", { name: "Approve and upload" });
  const refresh = page.getByRole("button", { name: "Check for draft" });
  const review = page.locator("section").filter({ has: refresh }).last();
  const unavailable = review.getByText("This draft is no longer available.", { exact: false });
  const heading = review.getByRole("heading", { name: "Review the extracted calculation" });
  const nonWorksheet = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 100;
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await choose.setInputFiles({
    name: "not-a-worksheet.png", mimeType: "image/png", buffer: Buffer.from(nonWorksheet, "base64"),
  });
  await attest.check();
  await approve.click();
  await expect(async () => {
    await refresh.click();
    await expect(unavailable).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  await expect(heading).toHaveCount(0);
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toHaveCount(0);
  await review.screenshot({ path: testInfo.outputPath("ollama-rejected-photo.png") });
  await page.getByRole("button", { name: "Discard and take a new photo" }).click();

  await choose.setInputFiles({ name: "worksheet.png", mimeType: "image/png", buffer: image });
  await attest.check();
  await approve.click();
  await expect(async () => {
    await refresh.click();
    await expect(heading.or(unavailable)).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 280_000, intervals: [1_000, 2_000, 5_000] });
  await expect(review.getByText("47 + 28 = 65", { exact: true })).toBeVisible();
  await expect(review.getByText("Marked incorrect on the worksheet.", { exact: true })).toBeVisible();
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toBeEnabled();
  await review.screenshot({ path: testInfo.outputPath("ollama-worksheet-review.png") });
});
