import { randomInt, randomUUID } from "node:crypto";
import { access, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import type { BrowserContext, Page, Route, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { reviewLocalWorksheet } from "../../shared/localWorksheetProof";
import { checkAdviceCopy, checkArchivePaging, checkLegacySummary, checkSavedAdvice } from "./practiceAdviceProof";
import { checkPollingRecovery } from "./progressPollingProof";
import { finishPerfectPractice, repeatAfterLostStart } from "./repeatPracticeProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

async function signIn(page: Page) {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

async function prepareMission(
  page: Page, context: BrowserContext, testInfo: TestInfo, local = false, tablet = context,
) {
  const pin = String(randomInt(10_000)).padStart(4, "0");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signIn(page);
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByText(/Practice hasn’t started/)).toBeVisible();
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
  await expect(kid.getByText("Coins: 100")).toBeVisible();
  await expect(kid.getByText(/practice will be ready when a parent confirms/)).toBeVisible();
  const start = kid.getByRole("button", { name: "Start practice" });
  await expect(start).toHaveCount(0);
  await kid.screenshot({ path: testInfo.outputPath("mission-waiting.png") });

  await page.getByRole("button", { name: "Worksheets" }).click();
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

test("the child resumes and practises again with no new worksheet @F-012", async ({
  page, context,
}, testInfo) => {
  const { kid, start } = await prepareMission(page, context, testInfo);
  await kid.bringToFront();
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
  const firstProblems = await finishPerfectPractice(kid);
  await expect(kid.getByText("Coins earned: 15")).toBeVisible();
  await expect(kid.getByText("Coins in your kingdom: 115")).toBeVisible();
  await expect(kid.getByText(/This was new work: 10 coins/)).toBeVisible();
  const again = kid.getByRole("button", { name: "Practise again" });
  await expect(again).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("mission-first-complete.png") });
  await repeatAfterLostStart(kid);
  const secondProblems = await finishPerfectPractice(kid);
  expect(secondProblems).toHaveLength(12);
  expect(secondProblems.every((problem) => !firstProblems.includes(problem))).toBe(true);
  await expect(kid.getByText("Coins earned: 8")).toBeVisible();
  await expect(kid.getByText("Coins in your kingdom: 123")).toBeVisible();
  await expect(kid.getByText(/This was review: 5 coins/)).toBeVisible();
  await kid.screenshot({ path: testInfo.outputPath("mission-repeat-complete.png") });
  await kid.getByRole("button", { name: "Back to the kingdom" }).click();
  await expect(kid.getByText("Coins: 123")).toBeVisible();
  await kid.reload();
  await expect(again).toBeEnabled();
  await kid.screenshot({ path: testInfo.outputPath("mission-repeat-home.png") });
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
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "View practice result" }).click();
  await expect(page.getByText("11 of 12", { exact: true })).toBeVisible();
  await expect(page.getByRole("definition").last()).toHaveText("10");
  await page.screenshot({ path: testInfo.outputPath("restarted-result.png"), fullPage: true });
});

async function completePractice(
  page: Page, context: BrowserContext, testInfo: TestInfo, local: boolean, mixed = false, tablet = context,
) {
  const { kid, pin, start } = await prepareMission(page, context, testInfo, local, tablet);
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
  if (mixed) {
    await page.getByRole("button", { name: "Dashboard" }).click();
    await expect(page.getByText("In progress")).toBeVisible();
    await expect(page.getByText("Unfinished")).toBeVisible();
    await expect(page.getByText(/Correct answer:/)).toHaveCount(0);
    await page.getByRole("button", { name: "Worksheets" }).click();
    await viewResult.click();
  }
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
    if (mixed && exercise === 1) {
      await answer.fill("0");
      await submit.click();
      await expect(kid.getByText(/Try once more/)).toBeVisible();
      await next.click();
    }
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
  await page.getByRole("button", { name: "Worksheets" }).click();
  await viewResult.click();
  await expect(page.getByText("11 of 12", { exact: true })).toBeVisible();
  await expect(page.getByRole("definition").last()).toHaveText(String(earned));
  const resultPanel = page.getByRole("heading", { name: "Practice result", exact: true }).locator("..");
  await resultPanel.screenshot({ path: testInfo.outputPath("runner-parent-result.png") });
  return kid;
}

async function checkAutomaticUpdate(page: Page, kid: Page, testInfo: TestInfo) {
  const cache = process.env.KNOWDOM_E2E_CACHE;
  if (!cache) throw new Error("Missing isolated F-003 fixture directory");
  await page.clock.install();
  await page.goto("/?lang=en");
  await page.bringToFront();
  const progress = page.getByRole("region", { name: /Practice progress/ });
  const initial = progress.getByText(/Worth celebrating: 11/);
  await expect(initial).toBeVisible();
  const dayChange = page.waitForResponse(async (response) =>
    response.url().includes("/documents/progress?") && response.ok() &&
    (await response.json()).updating === true);
  await writeFile(join(cache, "next-practice-day"), "");
  await dayChange;
  await expect(progress.getByRole("status")).toHaveText("Updating progress…");
  await expect(progress.getByRole("status")).toHaveCount(0);
  await expect(initial).toBeVisible();
  await writeFile(join(cache, "hold-progress"), "");
  const navigations: string[] = [];
  page.on("framenavigated", (frame) => {
    if (frame === page.mainFrame()) navigations.push(frame.url());
  });
  const focused = () => page.evaluate(() => document.hasFocus() && document.visibilityState === "visible");
  expect(await focused()).toBe(true);
  const latest = page.getByRole("heading", { name: "Latest practice" }).locator("..");
  await expect(latest.getByRole("definition")).toHaveText(["10", "1", "1"]);
  await expect(progress.getByRole("status")).toHaveCount(0);
  await checkPollingRecovery(page);

  const cached = page.waitForResponse((response) =>
    response.url().includes("/documents/progress?") && response.ok());
  const { through_mission_id: oldMission, through_practice_date: sameDate, updating } = await (await cached).json();
  expect(oldMission).toEqual(expect.any(String));
  expect(sameDate).toEqual(expect.any(String));
  expect(updating).toBe(false);
  let newMission: string | undefined;
  await page.route("**/documents/practice-history?*", async (route) => {
    const response = await route.fetch();
    const sessions = await response.json();
    const latestCompleted = sessions.find((session: { status: string }) => session.status === "completed");
    if (latestCompleted && latestCompleted.mission_id !== oldMission) {
      newMission = latestCompleted.mission_id;
      latestCompleted.practice_date = sameDate;
    }
    await route.fulfill({ response, json: sessions });
  });
  let releaseResponse = () => {};
  const delayed = new Promise<void>((resolve) => { releaseResponse = resolve; });
  let pendingHeld = false;
  const hold = async (route: Route) => {
    const response = await route.fetch();
    if (response.ok() && (await response.json()).updating === true) {
      pendingHeld = true;
      await delayed;
    }
    await route.fulfill({ response });
  };
  await page.route("**/documents/progress?*", hold);
  try {
    await completeSecondPractice(kid);
    await expect(latest.getByRole("definition")).toHaveText(["12", "0", "0"]);
    await expect.poll(() => newMission).toEqual(expect.any(String));
    expect(newMission).not.toBe(oldMission);
    await expect.poll(() => pendingHeld).toBe(true);
    await expect(progress.getByRole("status")).toHaveText("Updating progress…");
    await expect(initial).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("dashboard-cross-context-pending.png") });
  } finally {
    releaseResponse();
    await page.unrouteAll({ behavior: "wait" });
  }
  await writeFile(join(cache, "release-progress"), "");
  await expect(progress.getByText(/Worth celebrating: 23/)).toBeVisible();
  await expect(initial).toHaveCount(0);
  await expect(progress.getByRole("status")).toHaveCount(0);
  expect(await focused()).toBe(true);
  expect(navigations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath("dashboard-cross-context-ready.png") });
}

async function completeSecondPractice(kid: Page) {
  await kid.reload();
  await kid.getByRole("button", { name: "Practise again" }).click();
  const calculation = kid.getByRole("img", { name: /^\d.* \+ \d/ });
  for (let exercise = 0; exercise < 12; exercise++) {
    const total = additionTotal(await calculation.getAttribute("aria-label"));
    await kid.getByLabel("Your answer", { exact: true }).fill(String(total));
    await kid.getByRole("button", { name: "Check answer", exact: true }).click();
    await expect(kid.getByText("Correct!", { exact: true })).toBeVisible();
    await kid.getByRole("button", { name: "Continue", exact: true }).click();
  }
  await expect(kid.getByText(/^Coins earned: /)).toBeVisible();
}

async function checkComparisonCopy(page: Page, testInfo: TestInfo) {
  const legacyComparison = JSON.parse(await readFile(
    new URL("../../shared/fixtures/f003-legacy-comparison.json", import.meta.url), "utf8",
  ));
  const declined = {
    ...legacyComparison, kind: "declined", previous: 30, previous_total: 30, count: 0,
    band: { ...legacyComparison.band, feature: "noCarry" },
  };
  await page.route("**/documents/progress?*", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), observations: [
      legacyComparison,
      declined,
      { ...declined, topic_id: "A2", band: { ...declined.band, layout: "inline" } },
    ] } });
  });
  for (const [lang, columnTopic, higher, mentalTopic, lower, carry, noCarry, digits] of [
    ["en", "Column addition", "Higher first-try success rate", "Mental arithmetic", "Lower first-try success rate",
      "With carrying", "Without carrying", "Operand digits: 2, 2"],
    ["de", "Schriftliche Addition", "Höherer Anteil richtiger erster Versuche",
      "Kopfrechnen", "Niedrigerer Anteil richtiger erster Versuche", "Mit Übertrag", "Ohne Übertrag",
      "Stellen der Zahlen: 2, 2"],
  ] as const) {
    await page.goto(`/?lang=${lang}`);
    const progress = page.getByRole("region", { name: /Practice progress|Übungsfortschritt/ });
    for (const [topic, band, label, counts] of [[columnTopic, carry, higher, "18/36 → 10/10"],
      [columnTopic, noCarry, lower, "30/30 → 0/10"], [mentalTopic, noCarry, lower, "30/30 → 0/10"]]) {
      const summary = progress.locator("summary").filter({ hasText: topic }).filter({ hasText: `${band}: ${label}` });
      await expect(summary).toContainText(digits);
      await summary.click();
      const evidence = summary.locator("..").locator("p");
      await expect(evidence).toContainText(topic);
      await expect(evidence).toContainText(band);
      await expect(evidence).toContainText(counts);
    }
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 1100 });
      expect(await progress.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      await progress.screenshot({ path: testInfo.outputPath(`dashboard-topic-comparisons-${lang}-${width}.png`) });
    }
  }
  await page.unroute("**/documents/progress?*");
}

test("parent reconciles mixed results and sees progress update from another tablet @F-003", async ({
  page, context, browser,
}, testInfo) => {
  test.setTimeout(90_000);
  const tablet = await browser.newContext({
    baseURL: testInfo.project.use.baseURL, recordVideo: { dir: testInfo.outputDir },
  });
  const tabletErrors: string[] = [];
  tablet.on("console", (message) => { if (message.type() === "error") tabletErrors.push(message.text()); });
  tablet.on("weberror", (event) => tabletErrors.push(event.error().message));
  const kid = await completePractice(page, context, testInfo, false, true, tablet);
  await page.route("**/documents/practice-history?*", (route) => route.fulfill({ json: null }), { times: 1 });
  await page.reload();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("definition")).toHaveCount(0);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("definition")).toHaveText(["10", "1", "1"]);
  await expect(page.getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("listitem").first()).toContainText("Submitted: 0 → 0");
  await expect(page.getByRole("listitem").last()).toContainText(/Submitted: 0 → [1-9]/);
  await page.getByText(/Show first-try/).click();
  await expect(page.getByRole("listitem")).toHaveCount(12);
  await page.getByRole("button", { name: /All sessions/ }).click();
  await page.getByRole("button", { name: /12 of 12/ }).click();
  await expect(page.getByRole("definition")).toHaveText(["10", "1", "1"]);
  for (const lang of ["en", "de"]) {
    await page.goto(`/?lang=${lang}`);
    await expect(page.getByRole("definition")).toHaveText(["10", "1", "1"]);
    const progress = page.getByRole("region", { name: lang === "en" ? /Practice progress/ : /Übungsfortschritt/ });
    const success = progress.getByText(lang === "en" ? /Worth celebrating: 11/ : /Feiern: 11/);
    await expect(success).toBeVisible({ timeout: 45_000 });
    await success.click();
    await expect(progress.getByText(lang === "en" ? /11 of 12 exercises/ : /11 von 12 Aufgaben/)).toBeVisible();
    const calendar = page.getByRole("region", { name: /Last 30 days|Letzte 30 Tage/ });
    const days = calendar.getByRole("button");
    await expect(days).toHaveCount(30);
    await days.first().click();
    await expect(calendar.locator("p")).toContainText(/: 0/);
    await days.last().click();
    await expect(calendar.locator("p")).toContainText(/: 1 · .* (min active|Min. aktiv)/);
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 1100 });
      const main = page.getByRole("main");
      expect(await main.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`dashboard-${lang}-${width}.png`) });
      await progress.screenshot({ path: testInfo.outputPath(`dashboard-progress-${lang}-${width}.png`) });
      await calendar.screenshot({ path: testInfo.outputPath(`dashboard-calendar-${lang}-${width}.png`) });
    }
  }
  await checkAutomaticUpdate(page, kid, testInfo);
  await tablet.close();
  expect(tabletErrors).toEqual([]);
  await checkSavedAdvice(page, testInfo);
  await checkArchivePaging(page, testInfo);
  await checkAdviceCopy(page, testInfo);
  await checkLegacySummary(page);
  await checkComparisonCopy(page, testInfo);
  const other = await context.newPage();
  await other.goto("/?lang=en");
  await other.getByLabel("Email").fill("another@example.test");
  await other.getByLabel("Password").fill(process.env.KNOWDOM_TEST_PARENT_PASSWORD ?? "");
  await other.getByRole("button", { name: "Sign in" }).click();
  await other.getByRole("radio", { name: "Cloudwood" }).check();
  await other.getByRole("checkbox").check();
  await other.getByRole("button", { name: "Create profile" }).click();
  await expect(other.getByText(/Practice hasn’t started/)).toBeVisible();
  await expect(other.getByRole("definition")).toHaveCount(0);
  await other.getByRole("button", { name: "Practice history", exact: true }).click();
  await expect(other.getByText("No saved summaries on this page in this language.")).toBeVisible();

  const sessions = [15, 14, 13, 12, 11].map((day) => ({
    mission_id: randomUUID(), practice_date: `2026-12-${day}`, sequence: 1,
    status: "completed", coins: 10, active_ms: null,
    exercises: [{
      parameters: { operation: "division", operands: [23, 5] },
      answers: ["4R2", "4R3"], outcome: "retry", solution: "4R3", active_ms: null,
    }],
  }));
  await page.route("**/documents/practice-history?*", (route) => {
    const recent = new URL(route.request().url()).searchParams.get("recent") === "true";
    return route.fulfill({ json: recent ? sessions.slice(0, 4) : sessions });
  });
  await page.goto("/?lang=en");
  await expect(page.getByText("Practice time unavailable")).toHaveCount(4);
  await expect(page.locator("time")).toHaveText(["Dec 15, 2026", "Dec 14, 2026", "Dec 13, 2026", "Dec 12, 2026"]);
  await page.getByRole("button", { name: /Dec 14/ }).click();
  await expect(page.getByRole("complementary")).toContainText("Submitted: 4 R 2 → 4 R 3");
  await page.getByRole("button", { name: /All sessions/ }).click();
  await expect(page.locator("time")).toHaveCount(5);
  await page.getByRole("button", { name: /Dec 11/ }).click();
  await expect(page.getByText("Correct answer: 4 R 3")).toBeVisible();
});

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
