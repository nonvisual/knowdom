import { randomInt } from "node:crypto";

import { expect, test } from "@playwright/test";

test("parent pairs a separate tablet; child unlocks, locks and returns @F-010", async ({
  browser, page, context,
}, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  const pin = String(randomInt(10_000)).padStart(4, "0");
  const errors: string[] = [];
  page.on("pageerror", () => errors.push("pageerror"));
  page.on("console", (message) => { if (message.type() === "error") errors.push("console"); });

  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Deutsch" }).click();
  await expect(page.getByLabel("E-Mail")).toHaveValue(email);
  await page.getByRole("button", { name: "English" }).click();
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByText("Set up a tablet", { exact: true }).click();
  await expect(page.getByRole("link", { name: "Open child sign-in" })).toHaveAttribute("href", "/kid?lang=en");
  await page.getByLabel("Four-digit PIN").fill(pin);
  await page.getByLabel("Repeat PIN").fill(pin);
  await page.getByRole("button", { name: "Save PIN" }).click();
  await expect(page.getByText("A PIN is set.")).toBeVisible();
  await page.getByRole("button", { name: "Create pairing code" }).click();
  await expect(page.getByText("This code works once and expires in 10 minutes.")).toBeVisible();
  await page.getByRole("button", { name: "Copy code" }).click();
  await expect(page.getByText("Code copied.")).toBeVisible();
  const code = await page.evaluate(() => navigator.clipboard.readText());
  await page.evaluate(() => navigator.clipboard.writeText(""));
  await page.locator("details").filter({ hasText: "Set up a tablet" }).screenshot({
    path: testInfo.outputPath("parent-pairing.png"),
  });

  const tablet = await browser.newContext({
    baseURL: new URL(page.url()).origin,
    viewport: { width: 1280, height: 720 },
    recordVideo: { dir: testInfo.outputPath("tablet-video") },
  });
  try {
    const kid = await tablet.newPage();
    kid.on("pageerror", () => errors.push("pageerror"));
    kid.on("console", (message) => { if (message.type() === "error") errors.push("console"); });
    await kid.goto("/kid");
    await expect(kid.getByRole("heading", { name: "Dieses Tablet koppeln" })).toBeVisible();
    await kid.screenshot({ path: testInfo.outputPath("tablet-pairing.png") });
    await kid.getByLabel("Kopplungscode").fill(code);
    await kid.getByRole("button", { name: "Tablet koppeln" }).click();
    await kid.getByRole("button", { name: "Mein Profil" }).click();
    await kid.screenshot({ path: testInfo.outputPath("kid-pin.png") });
    await kid.getByLabel("Vierstellige PIN").fill(pin);
    await kid.getByRole("button", { name: "English" }).click();
    await expect(kid.getByLabel("Four-digit PIN")).toHaveValue(pin);
    await expect(kid).toHaveURL(/lang=en/);
    await kid.getByRole("button", { name: "Deutsch" }).click();
    await kid.getByRole("button", { name: "Entsperren" }).click();
    await expect(kid.getByText("Du bist angemeldet.")).toBeVisible();
    await kid.screenshot({ path: testInfo.outputPath("kid-unlocked.png") });
    await kid.getByRole("button", { name: "Tablet sperren" }).click();
    await expect(kid.getByRole("button", { name: "Mein Profil" })).toBeVisible();
    await kid.reload();
    await expect(kid.getByRole("button", { name: "Mein Profil" })).toBeVisible();
    await kid.getByRole("button", { name: "Mein Profil" }).click();
    await page.getByRole("button", { name: "Create pairing code" }).click();
    await page.getByRole("button", { name: "Copy code" }).click();
    await expect(page.getByText("Code copied.")).toBeVisible();
    const replacement = await page.evaluate(() => navigator.clipboard.readText());
    await page.evaluate(() => navigator.clipboard.writeText(""));
    await kid.getByRole("button", { name: "Neuen Kopplungscode verwenden" }).click();
    await kid.getByLabel("Kopplungscode").fill(replacement);
    await kid.getByRole("button", { name: "Tablet koppeln" }).click();
    await kid.getByRole("button", { name: "Mein Profil" }).click();
    await kid.getByLabel("Vierstellige PIN").fill(pin);
    await kid.getByRole("button", { name: "Entsperren" }).click();
    await expect(kid.getByText("Du bist angemeldet.")).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    await tablet.close();
  }
});
