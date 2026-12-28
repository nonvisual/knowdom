import { readFile } from "node:fs/promises";
import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";

export async function checkSavedAdvice(page: Page, testInfo: TestInfo) {
  for (const [locale, history, archiveName, saved, noAdvice, success] of [
    ["en", "Practice history", "Saved progress summaries", "Saved practice advice", /No time recommendation yet/, /Worth celebrating: 23/],
    ["de", "Übungsverlauf", "Gespeicherte Fortschrittsberichte", "Gespeicherte Übungsempfehlung", /Noch keine Zeitempfehlung/, /Feiern: 23/],
  ] as const) {
    await page.goto(`/?lang=${locale}`);
    await expect(page.getByText(success)).toBeVisible();
    await page.getByRole("button", { name: history, exact: true }).click();
    const archive = page.getByRole("region", { name: archiveName });
    const records = archive.locator(":scope > details");
    const latest = records.first();
    await latest.locator(":scope > summary").click();
    await expect(latest.getByRole("region", { name: saved })).toBeVisible();
    await expect(latest.getByText(noAdvice)).toBeVisible();
    await expect(latest.getByText(success)).toBeVisible();
    const target = await latest.getByRole("heading").innerText();
    if (locale === "en") {
      const rollover = records.nth(1);
      await rollover.locator(":scope > summary").click();
      await expect(rollover.getByText("This summary was saved without practice advice.")).toBeVisible();
      await expect(rollover.getByText(/Worth celebrating: 11/)).toBeVisible();
      const previous = records.nth(2);
      await previous.locator(":scope > summary").click();
      await expect(previous.getByRole("region", { name: saved })).toBeVisible();
      expect(await previous.getByRole("heading").innerText()).not.toBe(target);
    }
    await page.reload();
    await page.getByRole("button", { name: history, exact: true }).click();
    await latest.locator(":scope > summary").click();
    await expect(latest.getByRole("heading")).toHaveText(target);
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 1100 });
      expect(await archive.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      await archive.screenshot({ path: testInfo.outputPath(`dashboard-advice-history-${locale}-${width}.png`) });
    }
  }
}

export async function checkArchivePaging(page: Page, testInfo: TestInfo) {
  const path = "**/documents/progress-archive?*";
  let releaseFailure = () => {};
  const pendingFailure = new Promise<void>((resolve) => { releaseFailure = resolve; });
  let failOlderOnce = true;
  await page.route(path, async (route) => {
    const url = new URL(route.request().url());
    const index = url.searchParams.get("page");
    if (index === "1" && failOlderOnce) {
      failOlderOnce = false;
      await pendingFailure;
      await route.fulfill({ json: null });
      return;
    }
    // Split the real saved entries into two small pages; Postgres tests the actual page size.
    url.searchParams.set("page", "0");
    const response = await route.fetch({ url: url.toString() });
    const { entries } = await response.json();
    await route.fulfill({ response, json: {
      entries: index === "0" ? entries.slice(0, 1) : entries.slice(1),
      has_older: index === "0",
    } });
  });
  try {
    await page.goto("/?lang=en");
    const archive = page.getByRole("region", { name: "Saved progress summaries" });
    const entries = archive.locator(":scope > details");
    const older = archive.getByRole("button", { name: "Older summaries" });
    const newer = archive.getByRole("button", { name: "Newer summaries" });
    const expectPage = (index: string) => page.waitForResponse((response) => {
      const url = new URL(response.url());
      return url.pathname.endsWith("/progress-archive") && url.searchParams.get("page") === index &&
        url.searchParams.get("locale") === "en" && response.ok();
    });

    await Promise.all([expectPage("0"), page.getByRole("button", { name: "Practice history", exact: true }).click()]);
    await expect(entries).toHaveCount(1);
    await entries.first().locator(":scope > summary").click();
    await expect(archive.getByText(/Worth celebrating: 23/)).toBeVisible();
    await expect(newer).toHaveCount(0);
    await archive.screenshot({ path: testInfo.outputPath("dashboard-advice-history-page-1.png") });

    const failedPage = expectPage("1");
    await older.click();
    await expect(archive.getByRole("status")).toHaveText("Loading saved summaries…");
    releaseFailure();
    expect(await (await failedPage).json()).toBeNull();
    const retry = archive.getByRole("alert").getByRole("button", { name: "Progress unavailable. Try again" });
    await expect(retry).toBeVisible();
    await expect(archive.getByText("No saved summaries on this page in this language.")).toHaveCount(0);
    await expect(newer).toBeVisible();
    await expect(older).toHaveCount(0);
    await archive.screenshot({ path: testInfo.outputPath("dashboard-advice-history-page-error.png") });

    await Promise.all([expectPage("1"), retry.click()]);
    await expect(retry).toHaveCount(0);
    await expect(older).toHaveCount(0);
    await expect(entries).toHaveCount(2);
    await entries.first().locator(":scope > summary").click();
    await expect(archive.getByText(/Worth celebrating: 11/).first()).toBeVisible();
    await expect(archive.getByText(/Worth celebrating: 23/)).toHaveCount(0);
    await archive.screenshot({ path: testInfo.outputPath("dashboard-advice-history-page-2.png") });

    await Promise.all([expectPage("0"), newer.click()]);
    await expect(entries).toHaveCount(1);
    await entries.first().locator(":scope > summary").click();
    await expect(archive.getByText(/Worth celebrating: 23/)).toBeVisible();
    await expect(older).toBeVisible();
    await expect(newer).toHaveCount(0);
  } finally {
    releaseFailure();
    await page.unrouteAll({ behavior: "wait" });
  }
}

export async function checkAdviceCopy(page: Page, testInfo: TestInfo) {
  const path = "**/documents/progress?*";
  let stale = false;
  await page.route(path, async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: {
      ...await response.json(), tomorrow: stale ? "2026-03-31" : "2026-03-30",
      advice: {
        target_date: "2026-03-30", observed_days: 4, measured_days: 3, baseline_minutes: 6,
        reason: null, direction: "more", minutes: 7, focus: "A4",
        topics: [
          { topic_id: "A4", minutes: 4, exercises: 27, help_count: 12, help_sessions: 2 },
          { topic_id: "A2", minutes: 3, exercises: 9, help_count: 0, help_sessions: 0 },
        ],
        usual_time: { period: "evening", starts: 3, total_starts: 3, dates: 3 },
      },
    } });
  });
  for (const [locale, current, saved, total, focus, second, evidence, starts] of [
    ["en", "Tomorrow’s practice", "Saved practice advice", "7 min total", "Column addition · 4 min",
      "Mental arithmetic · 3 min", "Why this advice?", "3 of 3 sessions"],
    ["de", "Üben für morgen", "Gespeicherte Übungsempfehlung", "insgesamt 7 Min.", "Schriftliche Addition · 4 Min.",
      "Kopfrechnen · 3 Min.", "Warum diese Empfehlung?", "3 von 3 Einheiten"],
  ] as const) {
    stale = false;
    await page.goto(`/?lang=${locale}`);
    const advice = page.getByRole("region", { name: current, exact: true });
    await expect(advice).toContainText(total);
    await expect(advice.getByRole("listitem")).toHaveText([focus, second]);
    await advice.getByText(evidence).click();
    await expect(advice.getByText(starts, { exact: false })).toBeVisible();
    const target = (await advice.getByRole("heading").innerText()).replace(current, saved);
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 1100 });
      expect(await advice.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true);
      await advice.screenshot({ path: testInfo.outputPath(`dashboard-advice-${locale}-${width}.png`) });
    }
    stale = true;
    await expect(advice).toHaveCount(0);
    await expect(page.getByRole("region", { name: saved, exact: true }).getByRole("heading")).toHaveText(target);
  }
  await page.unroute(path);
}

export async function checkLegacySummary(page: Page) {
  await page.route("**/documents/progress-archive?*", async (route) => {
    const response = await route.fetch();
    const archive = await response.json();
    await route.fulfill({ response, json: {
      ...archive, entries: [{ ...archive.entries[0], advice: null }],
    } });
  }, { times: 1 });
  await page.getByRole("button", { name: "Übungsverlauf", exact: true }).click();
  const archive = page.getByRole("region", { name: "Gespeicherte Fortschrittsberichte" });
  await archive.locator(":scope > details > summary").click();
  await expect(archive.getByText("Dieser Bericht wurde ohne Übungsempfehlung gespeichert.")).toBeVisible();
  await expect(archive.getByText(/Feiern: 23/)).toBeVisible();
}

export async function checkComparisonCopy(page: Page, testInfo: TestInfo) {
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
  for (const [lang, columnTopic, higher, mentalTopic, lower, carry, noCarry, samePlace, digits] of [
    ["en", "Column addition", "Higher first-try success rate", "Mental arithmetic", "Lower first-try success rate",
      "With carrying", "Without carrying", "No place-value boundary to cross", "Operand digits: 2, 2"],
    ["de", "Schriftliche Addition", "Höherer Anteil richtiger erster Versuche",
      "Kopfrechnen", "Niedrigerer Anteil richtiger erster Versuche", "Mit Übertrag", "Ohne Übertrag",
      "Ohne Stellenübergang", "Stellen der Zahlen: 2, 2",
    ],
  ] as const) {
    await page.goto(`/?lang=${lang}`);
    const progress = page.getByRole("region", { name: /Practice progress|Übungsfortschritt/ });
    for (const [topic, band, label, counts] of [[columnTopic, carry, higher, "18/36 → 10/10"],
      [columnTopic, noCarry, lower, "30/30 → 0/10"], [mentalTopic, samePlace, lower, "30/30 → 0/10"]]) {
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
