import { randomInt } from "node:crypto";
import { readFile } from "node:fs/promises";

import { expect, test } from "../../shared/browserProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

test("the child waits for confirmation and resumes the same saved mission @F-012", async ({
  page, context,
}, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  const pin = String(randomInt(10_000)).padStart(4, "0");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByText("Set up a tablet", { exact: true }).click();
  await page.getByLabel("Four-digit PIN").fill(pin);
  await page.getByLabel("Repeat PIN").fill(pin);
  await page.getByRole("button", { name: "Save PIN" }).click();
  await page.getByRole("button", { name: "Create pairing code" }).click();
  await page.getByRole("button", { name: "Copy code" }).click();
  await expect(page.getByText("Code copied.")).toBeVisible();
  const pairingCode = await page.evaluate(() => navigator.clipboard.readText());
  await page.evaluate(() => navigator.clipboard.writeText(""));

  const kid = await context.newPage();
  await kid.goto("/kid?lang=en");
  await kid.getByLabel("Pairing code").fill(pairingCode);
  await kid.getByRole("button", { name: "Pair tablet" }).click();
  await kid.getByRole("button", { name: "My profile" }).click();
  await kid.getByLabel("Four-digit PIN").fill(pin);
  await kid.getByRole("button", { name: "Unlock" }).click();
  await expect(kid.getByText("Coins: 100")).toBeVisible();
  await expect(kid.getByText(/practice will be ready when a parent confirms/)).toBeVisible();
  const start = kid.getByRole("button", { name: "Start practice" });
  await expect(start).toHaveCount(0);
  await kid.screenshot({ path: testInfo.outputPath("mission-waiting.png") });

  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "worksheet.png", mimeType: "image/png", buffer: await readFile(worksheet),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });
  await expect(async () => {
    await page.getByRole("button", { name: "Check for draft" }).click();
    await expect(confirm).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  await confirm.click();
  await expect(page.getByText("Worksheet confirmed.")).toBeVisible();
  await kid.getByRole("button", { name: "Check for practice" }).click();
  await expect(start).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("mission-ready.png") });

  const started = kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/kid/missions"));
  await start.click();
  const saved = await started;
  expect(saved.status()).toBe(201);
  const snapshot: unknown = await saved.json();
  await expect(kid.getByText("Practice saved. Exercises: 12")).toBeVisible();
  const resumed = kid.waitForResponse((response) => response.url().endsWith("/kid/practice"));
  await kid.reload();
  expect(await (await resumed).json()).toMatchObject({ status: "started", mission: snapshot });
  await expect(kid.getByText("Practice saved. Exercises: 12")).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("mission-resumed.png") });
});
