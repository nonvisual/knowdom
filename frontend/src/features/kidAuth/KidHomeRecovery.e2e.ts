import { randomUUID } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

const waiting = { status: "waiting_for_confirmation", mission: null };
const ready = { status: "ready", mission: null };
const unauthorized = { code: "unauthorized" };
const homeError = "Practice could not be loaded. Try again.";

async function routeSession(page: Page) {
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

function openPin(page: Page) {
  return page.getByRole("button", { name: "My profile" }).click();
}

test("a current home read rejected with 401 returns to PIN @F-010", async ({ page }) => {
  await routeSession(page);
  await page.route("**/api/v1/kid/practice", (route) => route.fulfill({ json: waiting }));
  let treasuryReads = 0;
  await page.route("**/api/v1/kid/treasury", (route) => ++treasuryReads === 1
    ? route.fulfill({ json: { balance: 123 } })
    : route.fulfill({ status: 401, json: unauthorized }));

  await page.goto("/kid?lang=en");
  const coins = page.getByText("Coins: 123", { exact: true });
  await expect(coins).toBeVisible();
  await page.getByRole("button", { name: "Check for practice" }).click();
  await expect(page.getByRole("heading", { name: "Child sign-in" })).toBeVisible();
  await expect(coins).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "My kingdom" })).toHaveCount(0);
  await openPin(page);
  await expect(page.getByLabel("Four-digit PIN")).toBeEditable();
  expect(treasuryReads).toBe(2);
});

for (const status of [200, 401]) {
  test(`held old home response (${status}) cannot repaint or lock the renewed session @F-010`, async ({ page }) => {
    const renewed = await routeSession(page);
    await page.route("**/api/v1/kid/practice", (route) => route.fulfill({ json: renewed() ? waiting : ready }));
    await page.route("**/api/v1/kid/treasury", (route) => renewed()
      ? route.fulfill({ json: { balance: 321 } })
      : route.fulfill({ status, json: status === 200 ? { balance: 123 } : unauthorized }));

    // Hold after the native body read: aborting transport alone must not make this race pass.
    const release = "release-old-treasury-body";
    await page.addInitScript((event) => {
      const readJson = Response.prototype.json;
      let held = false;
      Response.prototype.json = async function (this: Response): Promise<unknown> {
        const body: unknown = await readJson.call(this);
        if (!held && this.url.endsWith("/api/v1/kid/treasury")) {
          held = true;
          await new Promise<void>((resolve) => {
            document.addEventListener(event, () => resolve(), { once: true });
            document.documentElement.dataset.heldTreasuryStatus = String(this.status);
          });
        }
        return body;
      };
    }, release);

    await page.goto("/kid?lang=en");
    await expect(page.locator("html")).toHaveAttribute("data-held-treasury-status", String(status));
    await expect(page.getByText("One moment…")).toBeVisible();
    await page.getByRole("button", { name: "Lock tablet" }).click();
    await expect(page.getByRole("heading", { name: "Child sign-in" })).toBeVisible();
    await openPin(page);
    await page.getByLabel("Four-digit PIN").fill("1234");
    await page.getByRole("button", { name: "Unlock", exact: true }).click();
    const freshCoins = page.getByText("Coins: 321", { exact: true });
    await expect(freshCoins).toBeVisible();

    await page.evaluate(async (event) => {
      document.dispatchEvent(new Event(event));
      // Let the response settle and React render any update before checking for its effects.
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
    }, release);
    await expect(freshCoins).toBeVisible();
    await expect(page.getByText("Coins: 123", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Start practice" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Child sign-in" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Lock tablet" })).toBeEnabled();
  });
}

test("a transient home read failure recovers on refresh @F-010", async ({ page }) => {
  await routeSession(page);
  let practiceReads = 0;
  await page.route("**/api/v1/kid/practice", (route) => ++practiceReads === 1
    ? route.fulfill({ status: 503, json: { code: "unavailable" } })
    : route.fulfill({ json: ready }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 456 } }));

  await page.goto("/kid?lang=en");
  const error = page.getByRole("alert");
  await expect(error).toHaveText(homeError);
  await expect(page.getByRole("button", { name: "Start practice" })).toHaveCount(0);
  await page.getByRole("button", { name: "Check for practice" }).click();
  await expect(page.getByRole("button", { name: "Start practice" })).toBeEnabled();
  await expect(page.getByText("Coins: 456", { exact: true })).toBeVisible();
  await expect(error).toHaveCount(0);
  expect(practiceReads).toBe(2);
});

test("a lost Start response retries with the same key and opens the saved mission @F-010", async ({ page }) => {
  await routeSession(page);
  const exercises = Array.from({ length: 12 }, () => randomUUID());
  const mission = {
    mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-15",
    status: "started", blocks: [{ topic_id: "A4", exercise_ids: exercises }],
  };
  let savedKey: string | undefined;
  const keys: (string | undefined)[] = [];
  await page.route("**/api/v1/kid/practice", (route) => route.fulfill({
    json: savedKey ? { status: mission.status, mission } : ready,
  }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route("**/api/v1/kid/missions", (route) => {
    expect(route.request().method()).toBe("POST");
    const key = route.request().headers()["idempotency-key"];
    keys.push(key);
    if (keys.length === 1) {
      savedKey = key;
      return route.abort("connectionreset");
    }
    if (!savedKey || key !== savedKey) return route.fulfill({ status: 409, json: { code: "idempotency_conflict" } });
    return route.fulfill({ status: 200, json: mission });
  });
  const progressPath = `/api/v1/kid/missions/${mission.mission_id}/progress`;
  await page.route("**/api/v1/kid/missions/*/progress", (route) =>
    new URL(route.request().url()).pathname === progressPath
      ? route.fulfill({ json: {
        status: "started", reward: null,
        prompt: { exercise_id: exercises[0], remaining: 12, phase: 1,
          parameters: { layout: "inline", operation: "addition", operands: [27, 38] } },
      } })
      : route.fulfill({ status: 404, json: { code: "unknown_mission" } }));

  await page.goto("/kid?lang=en");
  const start = page.getByRole("button", { name: "Start practice" });
  await start.click();
  await expect(page.getByRole("alert")).toHaveText(homeError);
  await expect(start).toBeEnabled();
  await expect(page.getByRole("heading", { name: "Arithmetic practice" })).toHaveCount(0);
  expect(savedKey).toMatch(/^[a-f0-9-]{36}$/);
  expect(keys).toEqual([savedKey]);

  const resumed = page.waitForResponse((response) =>
    new URL(response.url()).pathname === progressPath && response.ok());
  await start.click();
  await resumed;
  await expect(page.getByRole("img", { name: "27 + 38" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Your answer" })).toBeEditable();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(keys).toEqual([savedKey, savedKey]);
});
