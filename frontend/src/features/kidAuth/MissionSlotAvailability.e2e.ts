import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";

import { practiceHome, sideChooser } from "../../shared/practiceSlotsProof";
import { kingdomSnapshot } from "./kingdomProof";

test("restoring a skill does not reopen a stopped main mission that day @F-010", async ({ page }) => {
  const day = "2026-12-15";
  const main = {
    mission_id: randomUUID(), source_receipt_id: null, practice_date: day, status: "expired", sequence: 1, blocks: [],
  };
  let state = practiceHome({ day, main, mainStatus: "stopped" });
  const starts: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST") starts.push(new URL(request.url()).pathname);
  });
  await page.route("**/kid/session", (route) => route.fulfill({ json: {
    status: "unlocked", kid_id: randomUUID(), expires_at: new Date(Date.now() + 300_000).toISOString(),
  } }));
  await page.route("**/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route("**/kid/kingdom", (route) => route.fulfill({ json: kingdomSnapshot(100, 1) }));
  await page.route("**/kid/practice/home", (route) => route.fulfill({ json: state }));
  await page.goto("/kid?lang=en");

  const startMain = page.getByRole("button", { name: "Start main mission" });
  const done = page.getByText(/^Done for today!/);
  const chooser = sideChooser(page);
  await expect(page.getByText("This practice is closed.")).toBeVisible();
  await expect(chooser.open).toHaveCount(0);
  state = practiceHome({ day, main, mainStatus: "stopped", adventures: ["mixed"] });
  await page.getByRole("button", { name: "Check for practice" }).click();
  await expect(startMain).toHaveCount(0);
  await expect(done).toHaveCount(0);
  await chooser.open.click();
  await expect(chooser.mix).toBeChecked();
  await expect(chooser.familiar).toHaveCount(0);
  await expect(page.getByRole("combobox")).toHaveCount(0);
  await expect(chooser.start).toBeEnabled();
  await chooser.back.click();
  await page.reload();
  await expect(page.getByText("This practice is closed.")).toBeVisible();
  await expect(startMain).toHaveCount(0);
  await expect(chooser.open).toBeEnabled();

  state = practiceHome({ day: "2026-12-16", mainStatus: "ready", adventures: ["mixed"] });
  await page.getByRole("button", { name: "Check for practice" }).click();
  await expect(startMain).toBeEnabled();
  await expect(page.getByText("This practice is closed.")).toHaveCount(0);
  expect(starts).toEqual([]);
});

test("a stale familiar card returns the child to refreshed day-off choices @F-010", async ({ page }) => {
  let state = practiceHome({ adventures: ["mixed", "familiar", "retry"], schools: ["fresh"] });
  await page.route("**/kid/session", (route) => route.fulfill({ json: {
    status: "unlocked", kid_id: randomUUID(), expires_at: new Date(Date.now() + 300_000).toISOString(),
  } }));
  await page.route("**/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route("**/kid/practice/home", (route) => route.fulfill({ json: state }));
  await page.route("**/kid/missions/side", (route) => {
    expect(route.request().postDataJSON().selection).toEqual({ mode: "familiar", minutes: 5 });
    state = practiceHome({ adventures: ["mixed", "retry"], schools: ["fresh"] });
    return route.fulfill({ status: 409, json: { code: "mission_type_unavailable" } });
  });
  await page.goto("/kid?lang=de");
  const chooser = sideChooser(page, "de");
  await chooser.open.click();
  await chooser.familiar.check();
  await chooser.start.click();
  await expect(page.getByText("Dieses Abenteuer ist gerade nicht mehr da. Du kannst ein anderes wählen.")).toBeVisible();
  await chooser.open.click();
  await expect(chooser.familiar).toHaveCount(0);
  await expect(chooser.mix).toBeChecked();
  await expect(chooser.again).toBeEnabled();
  await expect(chooser.fresh).toBeEnabled();
});
