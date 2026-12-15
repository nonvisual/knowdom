import { expect, test } from "../../shared/browserProof";
import { reviewLocalWorksheet } from "../../shared/localWorksheetProof";

test("Ollama rejects a blank image and transcribes the answer and red cross on a worksheet @F-027-ollama", async ({ page }, testInfo) => {
  test.setTimeout(580_000);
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

  const blank = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 100;
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "blank.png", mimeType: "image/png", buffer: Buffer.from(blank, "base64"),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  const review = page.locator(".worksheet-photo");
  const unavailable = review.getByRole("alert").filter({ hasText: "This draft is no longer available." });
  const ready = review.getByRole("status").filter({ hasText: "Worksheet ready for review" });
  await expect(unavailable.or(ready)).toBeVisible({ timeout: 280_000 });
  await expect(unavailable).toBeVisible();
  await expect(ready).toHaveCount(0);
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toHaveCount(0);
  await review.screenshot({ path: testInfo.outputPath("ollama-rejected-photo.png") });
  await review.getByRole("button", { name: "Discard and take a new photo" }).click();

  await reviewLocalWorksheet(page, testInfo);
});
