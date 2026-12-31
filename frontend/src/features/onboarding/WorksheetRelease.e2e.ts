import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { expect, test } from "../../shared/browserProof";

test("a real reader preserves a full page through parent confirmation @F-027-release", async ({ page }, testInfo) => {
  test.setTimeout(900_000);
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing isolated parent");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox", { name: /I confirm/ }).check();
  await page.getByRole("button", { name: "Accept plan and create profile" }).click();
  await page.getByRole("button", { name: "Worksheets" }).click();

  // Deliberate errors distinguish transcription from solving the page.
  const rows = [
    [47, 28, 65], [36, 17, 53], [55, 29, 74], [24, 18, 42],
    [52, 16, 68], [31, 25, 56], [46, 39, 85], [18, 27, 45],
    [63, 24, 87], [58, 15, 73], [37, 46, 83], [26, 19, 45],
    [29, 32, 61], [48, 34, 82], [16, 57, 73], [35, 38, 63],
  ];
  const image = await page.evaluate((examples) => {
    const canvas = document.createElement("canvas");
    canvas.width = 920;
    canvas.height = 1720;
    const ink = canvas.getContext("2d");
    if (!ink) throw new Error("Missing worksheet canvas");
    ink.fillStyle = "white";
    ink.fillRect(0, 0, canvas.width, canvas.height);
    ink.font = "56px monospace";
    examples.forEach(([left, right, answer], index) => {
      const y = 120 + index * 100;
      ink.fillStyle = "#111";
      ink.fillText(`${left} + ${right} =`, 220, y);
      ink.fillStyle = "#1244a1";
      ink.fillText(String(answer), 560, y);
    });
    return canvas.toDataURL("image/png").split(",")[1];
  }, rows);
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "synthetic-release.png", mimeType: "image/png", buffer: Buffer.from(image, "base64"),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  const started = Date.now();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  const review = page.locator(".worksheet-photo");
  const ready = review.getByText("Worksheet ready for review", { exact: false });
  await expect(ready.or(review.getByRole("alert")).first()).toBeVisible({ timeout: 850_000 });
  await expect(ready).toBeVisible();
  await review.getByRole("button", { name: "Review individual answers" }).click();
  const items = review.getByRole("listitem");
  await expect(items).toHaveCount(rows.length);
  for (const [index, [left, right, answer]] of rows.entries()) {
    await expect(items.nth(index).locator("strong")).toHaveText(`${left} + ${right} = ${answer}`);
    await expect(items.nth(index).getByRole("checkbox")).not.toBeChecked();
  }
  await review.screenshot({ path: testInfo.outputPath("worksheet-release-review.png") });
  const confirmation = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/confirm"));
  await review.getByRole("button", { name: "Confirm worksheet" }).click();
  const receipt = await confirmation;
  expect(receipt.status()).toBe(200);
  expect((await receipt.json()).confirmed_items).toHaveLength(rows.length);
  await expect(review.getByText("Worksheet confirmed.", { exact: true })).toBeVisible();
  console.log(`Production worksheet proof: ${rows.length} confirmed rows in ${Date.now() - started} ms`);

  const dense = process.env.KNOWDOM_DENSE_PROOF;
  if (!dense) return; // Local reader only. Hosted runs retain their approved request budget.
  await review.getByRole("button", { name: "Upload another worksheet" }).click();
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles(join(dense, "mixed.png"));
  await review.getByRole("img", { name: "Worksheet photo to approve" }).screenshot({
    path: testInfo.outputPath("mixed-preview.png"),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  const mixedStart = Date.now();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  await expect(ready).toBeVisible({ timeout: 600_000 });
  await review.getByRole("button", { name: "Review individual answers" }).click();
  await expect(review.getByText(/Skipped tasks don’t count as mistakes/)).toBeVisible();
  type Label = { kind: string; numbers: number[]; answer: string | null };
  const labels: { rows: Label[] } = JSON.parse(await readFile(join(dense, "mixed.json"), "utf8"));
  const written = labels.rows.filter((row) => row.answer !== null);
  const number = new Intl.NumberFormat("de-DE").format;
  await expect(items.getByRole("checkbox")).toHaveCount(written.length);
  for (const { kind, numbers: [a, b], answer } of written) {
    if (!answer) throw new Error("Missing written reference");
    const [left, right] = answer.split("|").map(Number);
    const text = kind === "compare_natural" ? `${number(a)} ${answer} ${number(b)}`
      : [left, a, right].map(number).join(" · ");
    const row = items.filter({ hasText: text });
    await expect(row.getByRole("checkbox")).not.toBeChecked();
  }
  await page.screenshot({ path: testInfo.outputPath("mixed-review.png") });
  for (const index of [9, 17, 24, 31]) {
    await items.nth(index).scrollIntoViewIfNeeded();
    await page.screenshot({ path: testInfo.outputPath(`mixed-row-${index + 1}.png`) });
  }
  const mixedResult = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/confirm"));
  await review.getByRole("button", { name: "Confirm worksheet" }).click();
  const mixedReceipt = await mixedResult;
  expect(mixedReceipt.status()).toBe(200);
  const confirmed: { verdict: string }[] = (await mixedReceipt.json()).confirmed_items;
  expect(confirmed).toHaveLength(written.length);
  expect(confirmed.filter((item) => item.verdict === "incorrect")).toHaveLength(3);
  await expect(review.getByText("Worksheet confirmed.", { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("mixed-confirmed.png") });
  console.log(`Dense worksheet proof: ${confirmed.length} confirmed rows in ${Date.now() - mixedStart} ms`);
});
