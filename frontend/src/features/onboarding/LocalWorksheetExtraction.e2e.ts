import { expect, test } from "../../shared/browserProof";
import { reviewLocalWorksheet } from "../../shared/localWorksheetProof";

test("Ollama rejects a blank image and reads legacy and mixed addition worksheets @F-027-ollama", async ({ page }, testInfo) => {
  test.setTimeout(870_000);
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox", { name: /I confirm/ }).check();
  await page.getByRole("button", { name: "Accept plan and create profile" }).click();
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
  const unavailable = review.getByRole("alert").filter({ hasText: "We couldn’t read the worksheet." });
  const ready = review.getByRole("status").filter({ hasText: "Worksheet ready for review" });
  await expect(unavailable.or(ready)).toBeVisible({ timeout: 280_000 });
  await expect(unavailable).toBeVisible();
  await expect(ready).toHaveCount(0);
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toHaveCount(0);
  await review.screenshot({ path: testInfo.outputPath("ollama-rejected-photo.png") });
  await review.getByRole("button", { name: "Discard and take a new photo" }).click();

  await reviewLocalWorksheet(page, testInfo);
  await review.getByRole("button", { name: "Discard and take a new photo" }).click();

  // Identifier-free test sheet: black print and blue pen strokes drawn independently.
  const mixed = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 800;
    canvas.height = 600;
    const ink = canvas.getContext("2d");
    if (!ink) throw new Error("Missing worksheet canvas");
    ink.fillStyle = "white";
    ink.fillRect(0, 0, canvas.width, canvas.height);
    ink.translate(0, -64);
    ink.fillStyle = "#111";
    ink.font = "52px Arial";
    ink.fillText("34 + 16 =", 150, 225);
    ink.fillText("34 +", 150, 370);
    ink.fillText("= 50", 355, 370);
    ink.fillText("+ 16 = 50", 246, 515);
    ink.lineWidth = 2;
    ink.strokeRect(380, 181, 78, 55);
    ink.strokeRect(259, 326, 78, 55);
    ink.strokeRect(150, 471, 78, 55);
    ink.strokeStyle = "#1244a1";
    ink.lineWidth = 3;
    ink.lineCap = "round";
    ink.lineJoin = "round";
    ink.beginPath();
    ink.moveTo(274, 349);
    ink.lineTo(285, 340);
    ink.lineTo(283, 369);
    ink.moveTo(294, 341);
    ink.lineTo(318, 340);
    ink.quadraticCurveTo(308, 350, 302, 370);
    ink.moveTo(163, 487);
    ink.quadraticCurveTo(187, 479, 179, 495);
    ink.quadraticCurveTo(176, 499, 168, 499);
    ink.quadraticCurveTo(185, 497, 182, 510);
    ink.quadraticCurveTo(177, 521, 163, 514);
    ink.moveTo(209, 485);
    ink.lineTo(193, 486);
    ink.lineTo(190, 500);
    ink.quadraticCurveTo(211, 493, 211, 508);
    ink.quadraticCurveTo(205, 521, 190, 514);
    ink.stroke();
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "mixed-addition.png", mimeType: "image/png", buffer: Buffer.from(mixed, "base64"),
  });
  await page.getByRole("img", { name: "Worksheet photo to approve" }).screenshot({
    path: testInfo.outputPath("ollama-mixed-addition-preview.png"),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  await expect(unavailable.or(ready)).toBeVisible({ timeout: 280_000 });
  await expect(ready).toBeVisible();
  await review.getByRole("button", { name: "Review individual answers" }).click();
  const resultBlank = review.getByText("34 + 16 = □", { exact: true });
  const missingAddend = review.getByRole("listitem").filter({ hasText: "34 + □ = 50" });
  await expect(missingAddend).toContainText("Written answer: 17");
  await expect(missingAddend).toContainText("The answer is incorrect. Expected answer: 16");
  const firstAddend = review.getByRole("listitem").filter({ hasText: "□ + 16 = 50" });
  await expect(firstAddend).toContainText("Written answer: 35");
  await expect(firstAddend).toContainText("The answer is incorrect. Expected answer: 34");
  await expect(review.getByRole("button", { name: "Confirm worksheet" })).toBeEnabled();
  await firstAddend.scrollIntoViewIfNeeded();
  await expect(resultBlank).toBeInViewport({ ratio: 1 });
  await expect(missingAddend).toBeInViewport({ ratio: 1 });
  await expect(firstAddend.getByText("□ + 16 = 50", { exact: true })).toBeInViewport({ ratio: 1 });
  await expect(firstAddend.getByText("Written answer: 35")).toBeInViewport({ ratio: 1 });
  await expect(firstAddend.getByText("The answer is incorrect. Expected answer: 34")).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: testInfo.outputPath("ollama-mixed-addition-review.png") });
});
