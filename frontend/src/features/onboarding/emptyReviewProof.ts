import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";

export async function checkEmptyReview(page: Page, info: TestInfo) {
  const click = (name: string) => page.getByRole("button", { name, exact: true }).click();
  const empty = page.getByText("We couldn’t use any answers from this photo.", { exact: false });
  await expect(empty).toBeVisible();
  await expect(page.getByText(/Nothing counts as a mistake/)).toBeVisible();
  await expect(page.getByText(/whole page taken from above/)).toBeVisible();
  await expect(page.getByText(/Compare the detected tasks|Skipped tasks don’t count|No supported practice topics/)).toHaveCount(0);
  await click("Settings");
  await click("Deutsch");
  await click("Arbeitsblätter");
  await expect(page.getByText(/Nichts davon zählt als Fehler/)).toBeVisible();
  await expect(page.getByText(/Fotografiere das ganze Blatt von oben/)).toBeVisible();
  await expect(page.getByText(/Vergleiche die erkannten Aufgaben|Übersprungene Aufgaben zählen/)).toHaveCount(0);
  await page.locator(".worksheet-photo").screenshot({ path: info.outputPath("worksheet-empty-de.png") });
  await click("Einstellungen");
  await click("English");
  await click("Worksheets");
  await expect(empty).toBeVisible();
}
