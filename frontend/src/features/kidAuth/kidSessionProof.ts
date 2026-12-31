import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";
import { fixtureValley } from "../../shared/fixtures/valley";

type ValleyFixture = { balance?: number; turn?: number };

export async function routeQuietValley(page: Page, { balance = 0, turn = 0 }: ValleyFixture = {}) {
  await page.route("**/api/v1/kid/kingdom/valley", (route) => route.fulfill({ json: fixtureValley(balance, turn) }));
}

export async function routeSession(page: Page, valley?: ValleyFixture) {
  await routeQuietValley(page, valley);
  const kidId = randomUUID();
  const now = Date.now();
  let renewed = false;
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({
    json: {
      status: "unlocked", kid_id: kidId,
      expires_at: new Date(now + (renewed ? 600_000 : 300_000)).toISOString(),
    },
  }));
  await page.route("**/api/v1/kid/lock", (route) => route.fulfill({ status: 204 }));
  await page.route("**/api/v1/kid/unlock", (route) => {
    renewed = true;
    return route.fulfill({ json: { ok: true } });
  });
  return () => renewed;
}
