import { expect, test } from "../../shared/browserProof";

test("F-029 renders both locales in the browser", { tag: "@F-029" }, async ({ page }, testInfo) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Lernen mit Knowdom" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await page.screenshot({ path: testInfo.outputPath("bootstrap-de.png") });
  await page.goto("/?lang=en");
  await expect(page.getByRole("heading", { name: "Learn with Knowdom" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.screenshot({ path: testInfo.outputPath("bootstrap-en.png") });
});

test("synthetic bootstrap renders without browser errors", { tag: "@smoke" }, async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Lernen mit Knowdom" })).toBeVisible();
});

test("synthetic console error", { tag: "@smoke-console-error" }, async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Lernen mit Knowdom" })).toBeVisible();
  await Promise.all([
    page.waitForEvent("console", { predicate: (message) => message.type() === "error" }),
    page.evaluate(() => console.error("synthetic browser proof")),
  ]);
});

test("synthetic unhandled rejection", { tag: "@smoke-page-error" }, async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Lernen mit Knowdom" })).toBeVisible();
  await Promise.all([
    page.waitForEvent("pageerror"),
    page.evaluate(() => { void Promise.reject(new Error("synthetic browser proof")); }),
  ]);
});
