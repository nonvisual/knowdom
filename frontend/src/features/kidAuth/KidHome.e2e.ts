import { randomInt } from "node:crypto";
import { access, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import type { BrowserContext, Page, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { reviewLocalWorksheet } from "../../shared/localWorksheetProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

async function signIn(page: Page) {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function prepareMission(page: Page, context: BrowserContext, testInfo: TestInfo, local = false) {
  const pin = String(randomInt(10_000)).padStart(4, "0");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signIn(page);
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByText("Set up a tablet", { exact: true }).click();
  await page.getByLabel("Four-digit PIN").fill(pin);
  await page.getByLabel("Repeat PIN").fill(pin);
  await page.getByRole("button", { name: "Save PIN" }).click();
  await page.getByRole("button", { name: "Create pairing code" }).click();
  await page.getByRole("button", { name: "Copy code" }).click();
  await expect(page.getByText("Code copied.")).toBeVisible();
  const pairingCode = await page.evaluate(() => navigator.clipboard.readText());
  await page.evaluate(() => navigator.clipboard.writeText(""));

  const kid = await context.newPage();
  await kid.goto("/kid?lang=en");
  await kid.getByLabel("Pairing code").fill(pairingCode);
  await kid.getByRole("button", { name: "Pair tablet" }).click();
  await kid.getByRole("button", { name: "My profile" }).click();
  await kid.getByLabel("Four-digit PIN").fill(pin);
  await kid.getByRole("button", { name: "Unlock" }).click();
  await expect(kid.getByText("Coins: 100")).toBeVisible();
  await expect(kid.getByText(/practice will be ready when a parent confirms/)).toBeVisible();
  const start = kid.getByRole("button", { name: "Start practice" });
  await expect(start).toHaveCount(0);
  await kid.screenshot({ path: testInfo.outputPath("mission-waiting.png") });

  if (local) {
    await page.bringToFront();
    await reviewLocalWorksheet(page, testInfo);
  } else {
    await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
      name: "worksheet.png", mimeType: "image/png", buffer: await readFile(worksheet),
    });
    await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
    await page.getByRole("button", { name: "Approve and upload" }).click();
  }
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });
  await expect(confirm).toBeVisible({ timeout: 10_000 });
  await confirm.click();
  await expect(page.getByText("Worksheet confirmed.")).toBeVisible();
  await expect(page.locator("time")).toBeVisible();
  await page.locator(".worksheet-photo").screenshot({ path: testInfo.outputPath("receipt.png") });
  await kid.getByRole("button", { name: "Check for practice" }).click();
  await expect(start).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("mission-ready.png") });
  return { kid, pin, start };
}

test("the child waits for confirmation and resumes the same saved mission @F-012", async ({
  page, context,
}, testInfo) => {
  const { kid, start } = await prepareMission(page, context, testInfo);
  const started = kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/kid/missions"));
  await start.click();
  const saved = await started;
  expect(saved.status()).toBe(201);
  const snapshot: unknown = await saved.json();
  await expect(kid.getByRole("heading", { name: "Arithmetic practice" })).toBeVisible();
  const resumed = kid.waitForResponse((response) => response.url().endsWith("/kid/practice"));
  await kid.reload();
  expect(await (await resumed).json()).toMatchObject({ status: "started", mission: snapshot });
  await expect(kid.getByText("Practice saved. Exercises: 12")).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("mission-resumed.png") });
  await kid.route("**/missions/*/progress", async (route) => {
    const response = await route.fetch();
    const body = await response.text();
    const legacy = JSON.parse(body, (key, value: unknown) => key === "remaining" ? undefined : value);
    await route.fulfill({ response, json: legacy });
  }, { times: 1 });
  await kid.getByRole("button", { name: "Continue practice" }).click();
  await expect(kid.getByLabel("Your answer", { exact: true })).toBeEditable();
  await expect(kid.getByRole("progressbar")).toHaveCount(0);
});

function additionTotal(calculation: string | null) {
  if (!calculation) throw new Error("Missing addition prompt");
  return calculation.split(" + ").reduce((sum, operand) => sum + Number(operand.replaceAll(".", "")), 0);
}

test("numeric practice resumes the retry, reveals the answer and shows a committed reward @F-013", async ({
  page, context,
}, testInfo) => {
  await completePractice(page, context, testInfo, false);
});

test("local worksheet through committed practice and report @F-001-m1", async ({ page, context }, testInfo) => {
  test.setTimeout(450_000);
  await completePractice(page, context, testInfo, true);
  const cache = process.env.KNOWDOM_E2E_CACHE;
  if (!cache) throw new Error("Missing isolated restart directory");
  await writeFile(join(cache, "restart"), "");
  await expect(async () => access(join(cache, "ready"))).toPass({ timeout: 90_000 });
  await page.reload();
  await page.getByRole("button", { name: "View practice result" }).click();
  await expect(page.getByText("11 of 12", { exact: true })).toBeVisible();
  await expect(page.getByRole("definition").last()).toHaveText("10");
  await page.screenshot({ path: testInfo.outputPath("restarted-result.png"), fullPage: true });
});

async function completePractice(page: Page, context: BrowserContext, testInfo: TestInfo, local: boolean) {
  const { kid, pin, start } = await prepareMission(page, context, testInfo, local);
  const answer = kid.getByLabel("Your answer", { exact: true });
  const submit = kid.getByRole("button", { name: "Check answer", exact: true });
  const next = kid.getByRole("button", { name: "Continue", exact: true });
  const calculation = kid.getByRole("img", { name: /^\d.* \+ \d/ });
  const reward = kid.getByText(/^Coins earned: /);
  const viewResult = page.getByRole("button", { name: "View practice result" });

  await viewResult.click();
  await expect(page.getByText("The practice for this worksheet is not complete yet.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("runner-parent-pending.png") });

  await kid.bringToFront();
  await start.click();
  await expect(calculation).toBeVisible();
  const first = await calculation.getAttribute("aria-label");
  await answer.fill("0");
  await submit.click();
  await expect(kid.getByText(/Try once more/)).toBeVisible();
  await expect(submit).toHaveCount(0);
  await kid.getByRole("button", { name: "Lock tablet", exact: true }).click();
  await kid.getByRole("button", { name: "My profile" }).click();
  await kid.getByLabel("Four-digit PIN").fill(pin);
  await kid.getByRole("button", { name: "Unlock", exact: true }).click();
  await kid.getByRole("button", { name: "Continue practice" }).click();
  await expect(calculation).toHaveAttribute("aria-label", first ?? "");
  await expect(answer).toHaveValue("");
  await expect(kid.getByText(/Carry any tens/)).toBeVisible();
  await expect(kid.getByText("0 done · 12 left")).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("runner-retry.png") });

  await answer.fill("0");
  await submit.click();
  const germanNumber = new Intl.NumberFormat("de-DE");
  await expect(kid.getByText(`The answer is: ${germanNumber.format(additionTotal(first))}`)).toBeVisible();
  await expect(kid.getByText("1 done · 11 left")).toBeVisible();
  await expect(reward).toHaveCount(0);
  await kid.screenshot({ path: testInfo.outputPath("runner-reveal.png") });
  await next.click();

  for (let exercise = 1; exercise < 12; exercise++) {
    const total = additionTotal(await calculation.getAttribute("aria-label"));
    await answer.fill(String(total));
    await expect(reward).toHaveCount(0);
    await submit.click();
    await expect(kid.getByText("Correct!", { exact: true })).toBeVisible();
    if (local && exercise === 1) {
      await kid.getByText("Something wrong?", { exact: true }).click();
      await kid.getByRole("radio", { name: "The question was confusing." }).check();
      await kid.getByRole("button", { name: "Send report" }).click();
      await expect(kid.getByText("Report sent. You can keep practicing.")).toBeVisible();
      await kid.screenshot({ path: testInfo.outputPath("report-sent.png") });
    }
    await expect(reward).toHaveCount(0);
    await next.click();
  }

  await expect(reward).toBeVisible();
  await expect(kid.getByText("12 done · 0 left")).toBeVisible();
  await expect(reward).toHaveCSS("opacity", "1");
  const earned = Number((await reward.textContent())?.split(": ")[1]);
  expect(earned).toBeGreaterThan(0);
  await kid.screenshot({ path: testInfo.outputPath("runner-reward.png") });
  await kid.getByRole("button", { name: "Back to the kingdom" }).click();
  await expect(kid.getByText(`Coins: ${100 + earned}`, { exact: true })).toBeVisible();
  await kid.reload();
  await expect(kid.getByText(`Coins: ${100 + earned}`, { exact: true })).toBeVisible();
  await expect(reward).toHaveCount(0);

  await page.bringToFront();
  await page.getByRole("button", { name: "Check for result" }).click();
  await expect(page.getByText("11 of 12", { exact: true })).toBeVisible();
  await expect(page.getByRole("definition").last()).toHaveText(String(earned));
  await page.reload();
  await viewResult.click();
  await expect(page.getByText("11 of 12", { exact: true })).toBeVisible();
  await expect(page.getByRole("definition").last()).toHaveText(String(earned));
  const resultPanel = page.getByRole("heading", { name: "Practice result", exact: true }).locator("..");
  await resultPanel.screenshot({ path: testInfo.outputPath("runner-parent-result.png") });
}

test("the child can report a verdict and keep practicing @F-014", async ({
  page, context,
}, testInfo) => {
  const { kid, start } = await prepareMission(page, context, testInfo);
  await kid.bringToFront();
  await start.click();
  const answer = kid.getByLabel("Your answer", { exact: true });
  const check = kid.getByRole("button", { name: "Check answer", exact: true });
  const next = kid.getByRole("button", { name: "Continue", exact: true });
  const calculation = kid.getByRole("img", { name: /^\d.* \+ \d/ });
  for (let report = 1; report <= 4; report++) {
    const total = additionTotal(await calculation.getAttribute("aria-label"));
    await answer.fill(String(total));
    await check.click();
    await kid.getByText("Something wrong?", { exact: true }).click();
    await kid.getByRole("radio", { name: "The question was confusing." }).check();
    if (report === 4) await kid.screenshot({ path: testInfo.outputPath("report-reason.png"), fullPage: true });
    const filed = kid.waitForResponse((response) =>
      response.request().method() === "POST" && response.url().endsWith("/dispute"));
    await kid.getByRole("button", { name: "Send report" }).click();
    expect((await filed).status()).toBe(201);
    await expect(kid.getByText("Report sent. You can keep practicing.")).toBeVisible();
    if (report === 4) await kid.screenshot({ path: testInfo.outputPath("report-sent.png") });
    await next.click();
  }
  await expect(answer).toBeEditable();
});
