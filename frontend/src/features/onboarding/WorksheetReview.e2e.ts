import { readFile } from "node:fs/promises";

import { expect, test } from "../../shared/browserProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

test("a parent confirms a reviewed worksheet and sees the committed receipt @F-002", async ({ page }, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByRole("button", { name: "Worksheets" }).click();

  const choose = page.getByLabel("Take or choose a worksheet photo");
  const approve = page.getByRole("button", { name: "Approve and upload" });
  const attest = page.getByRole("checkbox", { name: /whole page is visible and legible/ });
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });

  const otherImage = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 100;
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await choose.setInputFiles({ name: "retake.png", mimeType: "image/png", buffer: Buffer.from(otherImage, "base64") });
  await attest.check();
  await approve.click();
  await expect(page.getByText("This draft is no longer available.", { exact: false })).toBeVisible({ timeout: 10_000 });
  await expect(confirm).toHaveCount(0);
  await page.getByRole("button", { name: "Discard and take a new photo" }).click();

  const file = { name: "worksheet.png", mimeType: "image/png", buffer: await readFile(worksheet) };
  const upload = async () => {
    await choose.setInputFiles(file);
    await attest.check();
    const posted = page.waitForResponse((response) =>
      response.request().method() === "POST" && response.url().endsWith("/documents"));
    await approve.click();
    return posted;
  };
  const first = await upload();
  expect(first.status()).toBe(202);
  const original = await first.json();
  await expect(confirm).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Discard and take a new photo" }).click();

  const retried = await upload();
  expect(retried.status()).toBe(202);
  expect(retried.request().postDataBuffer()).toEqual(first.request().postDataBuffer());
  expect(retried.request().headers()["idempotency-key"]).not.toBe(first.request().headers()["idempotency-key"]);
  const replacement = await retried.json();
  expect(replacement.document_id).not.toBe(original.document_id);
  expect(replacement.photo_id).not.toBe(original.photo_id);
  await expect(confirm).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText("47 + 28 = 65")).toBeVisible();
  const exclude = page.getByLabel("Exclude from practice");
  await exclude.check();
  await expect(confirm).toHaveCount(0);
  await exclude.uncheck();
  await page.screenshot({ path: testInfo.outputPath("worksheet-review.png"), fullPage: true });
  await confirm.click();
  await expect(page.getByRole("status")).toHaveText("Worksheet confirmed.");
  await expect(page.locator("time")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("worksheet-receipt.png"), fullPage: true });
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await expect(page.getByRole("status")).toHaveText("Worksheet confirmed.");
  await page.getByRole("button", { name: "Previous confirmed worksheets" }).click();
  await page.getByRole("button", { name: /Worksheet 1 ·/ }).click();
  await expect(page.getByRole("listitem")).toContainText(" + ");
});
