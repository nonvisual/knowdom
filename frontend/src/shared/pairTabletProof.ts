import { randomInt } from "node:crypto";
import type { Page } from "@playwright/test";

import { expect } from "./browserProof";
import { emberReadout } from "./practiceSlotsProof";

export async function pairTablet(page: Page, tablet = page.context()) {
  const pin = String(randomInt(10_000)).padStart(4, "0");
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByText("Set up a tablet", { exact: true }).click();
  await page.getByLabel("Four-digit PIN").fill(pin);
  await page.getByLabel("Repeat PIN").fill(pin);
  await page.getByRole("button", { name: "Save PIN" }).click();
  await page.getByRole("button", { name: "Create pairing code" }).click();
  await page.getByRole("button", { name: "Copy code" }).click();
  await expect(page.getByText("Code copied.")).toBeVisible();
  const pairingCode = await page.evaluate(() => navigator.clipboard.readText());
  await page.evaluate(() => navigator.clipboard.writeText(""));

  const kid = await tablet.newPage();
  await kid.goto("/kid?lang=en");
  await kid.getByLabel("Pairing code").fill(pairingCode);
  await kid.getByRole("button", { name: "Pair tablet" }).click();
  await kid.getByRole("button", { name: "My profile" }).click();
  await kid.getByLabel("Four-digit PIN").fill(pin);
  await kid.getByRole("button", { name: "Unlock" }).click();
  await expect(emberReadout(kid, 100)).toBeVisible();
  await expect(kid.getByRole("button", { name: "Start main mission" })).toBeEnabled();
  await kid.getByRole("button", { name: "Choose a side mission" }).click();
  await expect(kid.getByRole("radio", { name: "Fresh work" })).toHaveCount(0);
  await expect(kid.getByRole("radio", { name: "Reinforcement" })).toHaveCount(0);
  await expect(kid.getByRole("radio", { name: "Practise again" })).toHaveCount(0);
  await kid.getByRole("button", { name: "Go back" }).click();
  return { kid, pin };
}
