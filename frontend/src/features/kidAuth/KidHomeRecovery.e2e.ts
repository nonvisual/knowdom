import { randomUUID } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

const waiting = { status: "waiting_for_confirmation", mission: null, available_mission_types: [] };
const ready = { status: "ready", mission: null, available_mission_types: ["fresh"] };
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

function holdResponseBody(page: Page, path: string) {
  // Hold after the native body read: aborting transport alone must not make these races pass.
  return page.addInitScript((heldPath) => {
    const readJson = Response.prototype.json;
    let held = false;
    Response.prototype.json = async function (this: Response): Promise<unknown> {
      const body: unknown = await readJson.call(this);
      if (!held && this.url.endsWith(heldPath)) {
        held = true;
        await new Promise<void>((resolve) => {
          document.addEventListener("release-held-body", () => resolve(), { once: true });
          document.documentElement.dataset.heldResponseStatus = String(this.status);
        });
      }
      return body;
    };
  }, path);
}

function releaseResponseBody(page: Page) {
  return page.evaluate(async () => {
    document.dispatchEvent(new Event("release-held-body"));
    // Let the response settle and React render any update before checking for its effects.
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
  });
}

function savedMission(status: "started" | "completed" | "expired") {
  return {
    mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-15",
    status, sequence: 1, blocks: [{ topic_id: "A4", exercise_ids: Array.from({ length: 12 }, () => randomUUID()) }],
  };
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

    await holdResponseBody(page, "/api/v1/kid/treasury");

    await page.goto("/kid?lang=en");
    await expect(page.locator("html")).toHaveAttribute("data-held-response-status", String(status));
    await expect(page.getByText("One moment…")).toBeVisible();
    await page.getByRole("button", { name: "Lock tablet" }).click();
    await expect(page.getByRole("heading", { name: "Child sign-in" })).toBeVisible();
    await openPin(page);
    await page.getByLabel("Four-digit PIN").fill("1234");
    await page.getByRole("button", { name: "Unlock", exact: true }).click();
    const freshCoins = page.getByText("Coins: 321", { exact: true });
    await expect(freshCoins).toBeVisible();

    await releaseResponseBody(page);
    await expect(freshCoins).toBeVisible();
    await expect(page.getByText("Coins: 123", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Fresh work" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Reinforcement" })).toBeDisabled();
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
  await expect(page.getByRole("button", { name: "Fresh work" })).toHaveCount(0);
  await page.getByRole("button", { name: "Check for practice" }).click();
  await expect(page.getByRole("button", { name: "Fresh work" })).toBeEnabled();
  await expect(page.getByText("Coins: 456", { exact: true })).toBeVisible();
  await expect(error).toHaveCount(0);
  expect(practiceReads).toBe(2);
});

test("a lost Start response locks the other choice until the original start is retried @F-010", async ({ page }) => {
  await routeSession(page);
  const mission = savedMission("started");
  const exerciseId = mission.blocks[0].exercise_ids[0];
  let savedKey: string | undefined;
  const keys: (string | undefined)[] = [];
  await page.route("**/api/v1/kid/practice", (route) => route.fulfill({
    json: savedKey ? { status: mission.status, mission, available_mission_types: [] }
      : { ...ready, available_mission_types: ["fresh", "reinforcement"] },
  }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route("**/api/v1/kid/missions", (route) => {
    expect(route.request().method()).toBe("POST");
    const key = route.request().headers()["idempotency-key"];
    keys.push(key);
    expect(route.request().postDataJSON()).toEqual({ mission_type: "fresh" });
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
        prompt: { exercise_id: exerciseId, remaining: 12, phase: 1,
          parameters: { layout: "inline", operation: "addition", operands: [27, 38] } },
      } })
      : route.fulfill({ status: 404, json: { code: "unknown_mission" } }));

  await page.goto("/kid?lang=en");
  const start = page.getByRole("button", { name: "Fresh work" });
  const other = page.getByRole("button", { name: "Reinforcement" });
  await expect(other).toBeEnabled();
  await start.click();
  await expect(page.getByRole("alert")).toHaveText(homeError);
  await expect(start).toBeEnabled();
  await expect(other).toBeVisible();
  await expect(other).toBeDisabled();
  await expect(other).toHaveAccessibleDescription("Retry the last choice first.");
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

test("a Start POST rejected with 401 locks the sending session @F-010", async ({ page }) => {
  await routeSession(page);
  await page.route("**/api/v1/kid/practice", (route) => route.fulfill({ json: ready }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 123 } }));
  await page.route("**/api/v1/kid/missions", (route) => {
    expect(route.request().method()).toBe("POST");
    return route.fulfill({ status: 401, json: unauthorized });
  });
  await page.goto("/kid?lang=en");
  const coins = page.getByText("Coins: 123", { exact: true });
  const start = page.getByRole("button", { name: "Fresh work" });
  await expect(coins).toBeVisible();
  await start.click();
  await expect(page.getByRole("heading", { name: "Child sign-in" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "My kingdom" })).toHaveCount(0);
  await expect(coins).toHaveCount(0);
  await expect(start).toHaveCount(0);
  await openPin(page);
  await expect(page.getByLabel("Four-digit PIN")).toBeEditable();
});

for (const status of [401, 200]) {
  test(`held Start POST ${status} cannot lock or refresh the renewed session @F-010`, async ({ page }) => {
    const renewed = await routeSession(page);
    let practiceReads = 0;
    let treasuryReads = 0;
    await page.route("**/api/v1/kid/practice", (route) => {
      practiceReads++;
      return route.fulfill({ json: renewed() ? waiting : ready });
    });
    await page.route("**/api/v1/kid/treasury", (route) => {
      treasuryReads++;
      return route.fulfill({ json: { balance: renewed() ? 321 : 123 } });
    });
    await page.route("**/api/v1/kid/missions", (route) => {
      expect(route.request().method()).toBe("POST");
      expect(renewed()).toBe(false);
      return route.fulfill({ status, json: status === 401 ? unauthorized : savedMission("completed") });
    });
    await holdResponseBody(page, "/api/v1/kid/missions");

    await page.goto("/kid?lang=en");
    const start = page.getByRole("button", { name: "Fresh work" });
    await expect(page.getByText("Coins: 123", { exact: true })).toBeVisible();
    await start.click();
    await expect(page.locator("html")).toHaveAttribute("data-held-response-status", String(status));
    await expect(start).toBeDisabled();
    await page.getByRole("button", { name: "Lock tablet" }).click();
    await expect(page.getByRole("heading", { name: "Child sign-in" })).toBeVisible();
    await openPin(page);
    await page.getByLabel("Four-digit PIN").fill("1234");
    await page.getByRole("button", { name: "Unlock", exact: true }).click();
    const freshCoins = page.getByText("Coins: 321", { exact: true });
    await expect(freshCoins).toBeVisible();

    await releaseResponseBody(page);
    await expect(freshCoins).toBeVisible();
    await expect(page.getByText("Coins: 123", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Child sign-in" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Check for practice" })).toBeEnabled();
    expect({ practiceReads, treasuryReads }).toEqual({ practiceReads: 2, treasuryReads: 2 });
  });
}

for (const [status, message, failRead] of [
  ["completed", "Practice complete!", null],
  ["expired", "This practice is closed.", null],
  ["completed", "Practice complete!", "practice"],
  ["expired", "This practice is closed.", "treasury"],
] as const) {
  const readResult = failRead ? `one ${failRead} failure` : "successful refresh";
  test(`Start replay (${status}, ${readResult}) reloads home without opening the runner @F-010`, async ({ page }) => {
    await routeSession(page);
    const mission = savedMission(status);
    let replayed = false;
    let practiceReads = 0;
    let treasuryReads = 0;
    const writes: string[] = [];
    const runnerReads: string[] = [];
    page.on("request", (request) => {
      const path = new URL(request.url()).pathname;
      if (!path.startsWith("/api/v1/kid/")) return;
      if (request.method() !== "GET") writes.push(`${request.method()} ${path}`);
      else if (path.startsWith("/api/v1/kid/missions/")) runnerReads.push(path);
    });
    await page.route("**/api/v1/kid/practice", (route) => {
      practiceReads++;
      if (failRead === "practice" && practiceReads === 2) return route.fulfill({ status: 503, json: { code: "unavailable" } });
      return route.fulfill({ json: replayed ? { status, mission, available_mission_types: status === "completed" ? ["reinforcement"] : [] } : ready });
    });
    await page.route("**/api/v1/kid/treasury", (route) => {
      treasuryReads++;
      if (failRead === "treasury" && treasuryReads === 2) return route.fulfill({ status: 503, json: { code: "unavailable" } });
      return route.fulfill({ json: { balance: replayed ? 107 : 100 } });
    });
    await page.route("**/api/v1/kid/missions", (route) => {
      replayed = true;
      return route.fulfill({ status: 200, json: mission });
    });

    await page.goto("/kid?lang=en");
    const start = page.getByRole("button", { name: "Fresh work" });
    await expect(page.getByText("Coins: 100", { exact: true })).toBeVisible();
    await start.click();
    await expect(page.getByRole("heading", { name: "My kingdom" })).toBeVisible();
    const error = page.getByRole("alert");
    if (failRead) {
      await expect(error).toHaveText(homeError);
      await expect(start).toHaveCount(0);
      await expect(page.getByText("Coins: 100", { exact: true })).toHaveCount(0);
      await page.getByRole("button", { name: "Check for practice" }).click();
    }

    await expect(page.getByText(message, { exact: true })).toBeVisible();
    await expect(page.getByText("Coins: 107", { exact: true })).toBeVisible();
    await expect(error).toHaveCount(0);
    await expect(page.getByText("Coins: 100", { exact: true })).toHaveCount(0);
    await expect(start).toBeDisabled();
    await expect(start).toHaveAccessibleDescription("Ask a parent to confirm a new worksheet.");
    const review = page.getByRole("button", { name: "Reinforcement" });
    if (status === "completed") await expect(review).toBeEnabled();
    else await expect(review).toBeDisabled();
    await expect(page.getByRole("button", { name: "Continue practice" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Back to the kingdom" })).toHaveCount(0);
    const expectedReads = failRead ? 3 : 2;
    expect({ practiceReads, treasuryReads }).toEqual({ practiceReads: expectedReads, treasuryReads: expectedReads });
    expect(runnerReads).toEqual([]);
    expect(writes).toEqual(["POST /api/v1/kid/missions"]);
  });
}

function routeSavedProgress(page: Page, mission: ReturnType<typeof savedMission>, reads: string[]) {
  return page.route("**/api/v1/kid/missions/*/progress", (route) => {
    reads.push(new URL(route.request().url()).pathname);
    return route.fulfill({ json: {
      status: "started", reward: null,
      prompt: {
        exercise_id: mission.blocks[0]!.exercise_ids[0], remaining: 12, phase: 1,
        parameters: { layout: "inline", operation: "addition", operands: [27, 38] },
      },
    } });
  });
}

test("a completed voluntary round offers another round without a daily flag @F-012", async ({ page }) => {
  await routeSession(page);
  const saved = savedMission("started");
  const mission = {
    ...saved, source_receipt_id: null,
    blocks: [{ topic_id: "A4", exercise_ids: saved.blocks[0]!.exercise_ids.slice(0, 6) }],
  };
  let completed = false;
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 108 } }));
  await page.route("**/api/v1/kid/practice", (route) => route.fulfill({ json: {
    ...ready, practice_date: mission.practice_date, daily_completed: false,
    status: completed ? "completed" : "ready",
    mission: completed ? { ...mission, status: "completed" } : null,
    available_mission_types: [completed ? "extra" : "voluntary"],
    estimated_minutes: completed ? 10 : 5,
  } }));
  await page.route("**/api/v1/kid/missions", (route) => {
    expect(route.request().postDataJSON()).toEqual({ mission_type: "voluntary", practice_date: mission.practice_date });
    return route.fulfill({ status: 201, json: mission });
  });
  // The runner loads an already completed round, as it would after a
  // completion on another tablet.
  await page.route("**/api/v1/kid/missions/*/progress", (route) => {
    completed = true;
    return route.fulfill({ json: {
      status: "completed", prompt: null, reward: { amount: 8, balance_after: 108 },
    } });
  });
  await page.goto("/kid?lang=en");
  await expect(page.getByText("About 5 min.")).toBeVisible();
  await page.getByRole("button", { name: "Practice if you like" }).click();
  await expect(page.getByRole("heading", { name: "Practice complete!" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Another round" })).toBeEnabled();
  await expect(page.getByText(/^Done for today!/)).toHaveCount(0);
});

test("a stale extra choice refreshes to today's lesson without replacing school choices @F-012", async ({ page }) => {
  await routeSession(page);
  const completed = { ...savedMission("completed"), source_receipt_id: null };
  const schoolChoices = ["fresh", "reinforcement"];
  let rolledOver = false;
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 110 } }));
  await page.route("**/api/v1/kid/practice", (route) => route.fulfill({
    json: rolledOver
      ? { ...ready, available_mission_types: ["daily", ...schoolChoices], daily_completed: false }
      : { status: "completed", mission: completed, available_mission_types: ["extra", ...schoolChoices], daily_completed: true },
  }));
  await page.route("**/api/v1/kid/missions", (route) => {
    expect(route.request().postDataJSON()).toEqual({ mission_type: "extra", after_mission_id: completed.mission_id });
    rolledOver = true;
    return route.fulfill({ status: 409, json: { code: "mission_type_unavailable" } });
  });

  await page.goto("/kid?lang=en");
  const another = page.getByRole("button", { name: "Another round" });
  const daily = page.getByRole("button", { name: "Start today’s practice" });
  const done = page.getByText(/^Done for today!/);
  const fresh = page.getByRole("button", { name: "Fresh work" });
  const reinforcement = page.getByRole("button", { name: "Reinforcement" });
  await expect(done).toBeVisible();
  await expect(fresh).toBeEnabled();
  await expect(reinforcement).toBeEnabled();
  await expect(daily).toHaveCount(0);

  await another.click();
  await expect(daily).toBeEnabled();
  await expect(another).toHaveCount(0);
  await expect(done).toHaveCount(0);
  await expect(fresh).toBeEnabled();
  await expect(reinforcement).toBeEnabled();
  await expect(page.getByRole("heading", { name: "Arithmetic practice" })).toHaveCount(0);
  expect(await page.evaluate(() => sessionStorage.getItem("knowdom.pendingPracticeStart"))).toBeNull();
});

for (const failRead of [false, true]) {
  test(`stale mission choice refreshes availability ${failRead ? "after read retry" : "directly"} @F-012`, async ({ page }) => {
    await routeSession(page);
    const mission = savedMission("started");
    const keys: string[] = [];
    const progress: string[] = [];
    let practiceReads = 0;
    await routeSavedProgress(page, mission, progress);
    await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
    await page.route("**/api/v1/kid/practice", (route) => {
      practiceReads++;
      if (practiceReads === 1) return route.fulfill({ json: { ...ready, available_mission_types: ["reinforcement"] } });
      if (practiceReads === 2 && failRead) return route.fulfill({ status: 503, json: { code: "unavailable" } });
      return route.fulfill({ json: ready });
    });
    await page.route("**/api/v1/kid/missions", (route) => {
      keys.push(route.request().headers()["idempotency-key"]);
      if (keys.length === 1) {
        expect(route.request().postDataJSON()).toEqual({ mission_type: "reinforcement" });
        return route.fulfill({ status: 409, json: { code: "mission_type_unavailable" } });
      }
      expect(route.request().postDataJSON()).toEqual({ mission_type: "fresh" });
      return route.fulfill({ status: 201, json: mission });
    });

    await page.goto("/kid?lang=en");
    const stale = page.getByRole("button", { name: "Reinforcement" });
    const fresh = page.getByRole("button", { name: "Fresh work" });
    await stale.click();
    if (failRead) {
      await expect(page.getByRole("alert")).toHaveText(homeError);
      await expect(stale).toHaveCount(0);
      await expect(fresh).toHaveCount(0);
      await page.getByRole("button", { name: "Check for practice" }).click();
    }
    await expect(fresh).toBeEnabled();
    await expect(stale).toBeDisabled();
    await expect(page.getByRole("heading", { name: "Arithmetic practice" })).toHaveCount(0);
    expect(practiceReads).toBe(failRead ? 3 : 2);
    expect(progress).toEqual([]);
    expect(keys).toEqual([expect.stringMatching(/^[a-f0-9-]{36}$/)]);
    expect(await page.evaluate(() => sessionStorage.getItem("knowdom.pendingPracticeStart"))).toBeNull();

    await fresh.click();
    await expect(page.getByRole("textbox", { name: "Your answer" })).toBeEditable();
    expect(progress).toEqual([`/api/v1/kid/missions/${mission.mission_id}/progress`]);
    expect(keys).toHaveLength(2);
    expect(keys[1]).toMatch(/^[a-f0-9-]{36}$/);
    expect(keys[1]).not.toBe(keys[0]);
  });
}
