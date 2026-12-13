import { expect, test } from "@playwright/test";

test("F-029 renders both locales in the browser", async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Lernen mit Knowdom" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await page.screenshot({ path: testInfo.outputPath("bootstrap-de.png") });
  await page.goto("/?lang=en");
  await expect(page.getByRole("heading", { name: "Learn with Knowdom" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.screenshot({ path: testInfo.outputPath("bootstrap-en.png") });
  expect(errors).toEqual([]);
});
