import { expect, test } from "@playwright/test";

import { practiceHome, sideChooser } from "../../shared/practiceSlotsProof";
import { routeSession } from "./kidSessionProof";

test("the tablet shows a practice check while waiting and reflects new choices @F-010", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1180 });
  await routeSession(page);
  let releaseRefresh = () => {};
  const heldRefresh = new Promise<void>((resolve) => { releaseRefresh = resolve; });
  let practiceReads = 0;
  await page.route("**/api/v1/kid/practice/home", async (route) => {
    const read = ++practiceReads;
    if (read === 2) await heldRefresh;
    await route.fulfill({ json: read < 3 ? practiceHome() : practiceHome({ schools: ["fresh"] }) });
  });
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 123 } }));

  await page.goto("/kid?lang=en");
  const refresh = page.getByRole("button", { name: "Check for practice" });
  const checking = page.getByRole("status").filter({ hasText: "Checking for practice…" });
  await expect(refresh).toBeEnabled();
  await expect(sideChooser(page).open).toHaveCount(0);
  try {
    await refresh.click();
    await expect(refresh).toBeDisabled();
    await expect(checking).toBeVisible();
  } finally {
    releaseRefresh();
  }
  await expect(refresh).toBeEnabled();
  await expect(checking).toHaveCount(0);
  await expect(sideChooser(page).open).toHaveCount(0);

  let releaseSession = () => {};
  const heldSession = new Promise<void>((resolve) => { releaseSession = resolve; });
  await page.route("**/api/v1/kid/session", async (route) => {
    await heldSession;
    await route.fallback();
  }, { times: 1 });
  const restoring = page.getByRole("status").filter({ hasText: "One moment…" });
  try {
    await page.reload();
    await expect(restoring).toBeVisible();
  } finally {
    releaseSession();
  }
  await expect(sideChooser(page).open).toBeEnabled();
  await expect(restoring).toHaveCount(0);
  await expect(checking).toHaveCount(0);
  expect(practiceReads).toBe(3);
});
