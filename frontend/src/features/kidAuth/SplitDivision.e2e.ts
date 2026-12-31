import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { proofMessage } from "../../shared/localeProof";
import { launchSide, practiceHome, sideChooser } from "../../shared/practiceSlotsProof";
import { routeQuietValley } from "./kidSessionProof";

// Simulated HTTP responses: 96 : 4 is the fresh example in #154.
async function splitFixture(page: Page, reveal: boolean) {
  await routeQuietValley(page);
  const first = randomUUID();
  const next = randomUUID();
  const mission = {
    mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-17",
    status: "started", sequence: 1, blocks: [
      { topic_id: "A3", exercise_ids: [first, next, ...Array.from({ length: 10 }, () => randomUUID())] },
    ],
  };
  const layout = "a3_split_division_v1";
  const parameters = { layout, operation: "division", topic_id: "A3", operands: [96, 4, 80, 16] };
  const firstAnswer = { left: "19", right: "5", total: "24" };
  const retry = { left: "20", right: reveal ? "5" : "4", total: "24" };
  let started = false;
  let phase = 1;
  let frozen: { body: unknown; key: string; verdict: object } | undefined;
  const progress = () => ({
    status: "started", reward: null,
    prompt: phase <= 2 ? {
      exercise_id: first, phase, remaining: 12, parameters,
      ...(phase === 2 ? { split_retry: { ...firstAnswer, wrong: "left" } } : {}),
    } : {
      exercise_id: next, phase: 1, remaining: 11, ordinary_review: true,
      parameters: { layout: "inline", operation: "division", operands: [24, 6] },
    },
  });
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({
    json: { status: "unlocked", kid_id: mission.source_receipt_id, expires_at: new Date(Date.now() + 180_000).toISOString() },
  }));
  await page.route("**/api/v1/kid/lock", (route) => route.fulfill({ status: 204 }));
  await page.route("**/api/v1/kid/unlock", (route) => route.fulfill({ json: { ok: true } }));
  await page.route("**/api/v1/kid/practice/home", (route) => route.fulfill({
    json: practiceHome({ day: mission.practice_date, side: started ? mission : null, schools: started ? [] : ["fresh"] }),
  }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route("**/api/v1/kid/missions/side", (route) => {
    started = true;
    return route.fulfill({ status: 201, json: mission });
  });
  await page.route(`**/missions/${mission.mission_id}/progress`, (route) => route.fulfill({ json: progress() }));
  await page.route(`**/exercises/${first}/attempts`, (route) => {
    const body = route.request().postDataJSON();
    const key = route.request().headers()["idempotency-key"];
    if (frozen && body.phase === 1) {
      expect({ body, key }).toEqual({ body: frozen.body, key: frozen.key });
      return route.fulfill({ status: 200, json: frozen.verdict });
    }
    expect(body).toMatchObject({ answer: { layout, ...(phase === 1 ? firstAnswer : retry) }, phase });
    const ordinal = phase++;
    const verdict = {
      attempt_id: randomUUID(), exercise_id: first, ordinal, rule_version: "split-division.v1",
      verdict: ordinal === 1 || reveal ? "incorrect" : "correct",
      reveal_answer: ordinal === 2 && reveal ? "20|4|24" : null,
      progress: progress(),
    };
    if (ordinal === 1) {
      frozen = { body, key, verdict };
      return route.fulfill({ status: 201, body: "" }); // committed, but response body unavailable
    }
    return route.fulfill({ status: 201, json: verdict });
  });
  return { phase: () => phase };
}

for (const locale of ["en", "de"] as const) {
  const copy = (key: Parameters<typeof proofMessage>[1]) => proofMessage(locale, key);
  const method = locale === "de"
    ? "Teile beide Teile durch 4. Addiere die Ergebnisse." : "Divide both parts by 4. Then add the results.";
  const checkAll = locale === "de" ? "Prüfe auch deine anderen Antworten." : "Check your other answers too.";
  for (const reveal of [false, true]) {
    test(`split working, ${reveal ? "reveal" : "corrected retry"} (${locale}, simulated API) @F-013`, async ({ page }, info) => {
      await page.setViewportSize({ width: 375, height: 760 });
      const fixture = await splitFixture(page, reveal);
      await page.goto(`/kid?lang=${locale}`);
      await launchSide(page, "fresh", locale);
      const left = page.getByRole("textbox", { name: new RegExp(copy("split.left")) });
      const right = page.getByRole("textbox", { name: new RegExp(copy("split.right")) });
      const total = page.getByRole("textbox", { name: new RegExp(copy("split.total")) });
      const button = (key: Parameters<typeof proofMessage>[1]) => page.getByRole("button", { name: copy(key), exact: true });

      await expect(left).toBeFocused();
      const reviewLabel = copy("parent.ordinaryReview");
      const source = page.getByText(copy("runner.worksheetSource"), { exact: true });
      await expect(source).toBeVisible();
      await expect(page.getByText(reviewLabel, { exact: true })).toHaveCount(0);
      await left.fill("99");
      await button("tablet.lock").click();
      await expect(page.getByRole("heading", { name: copy("tablet.kidHeading") })).toBeVisible();
      await expect(left).toHaveCount(0);
      await button("tablet.avatar").click();
      await page.getByLabel(copy("tablet.pin")).fill("1234");
      await button("tablet.unlock").click();
      await sideChooser(page, locale).resume.click();
      await expect(left).toBeFocused();
      await expect(left).toHaveValue("");
      await expect(page.getByText("96 : 4 = □", { exact: true })).toBeVisible();
      await expect(page.getByText(copy("split.use"), { exact: true })).toBeVisible();
      const splitLine = page.getByText("96 = 80 + 16", { exact: true });
      await expect(splitLine).toBeVisible();
      await expect(splitLine).toHaveCSS("white-space", "nowrap");
      await expect(page.getByText(method, { exact: true })).toBeVisible();
      await page.screenshot({ path: info.outputPath("split-method-phone.png"), fullPage: true });
      await expect(right).toHaveCount(0);
      await expect(total).toHaveCount(0);
      await left.fill("1");
      await expect(left).toBeFocused();
      await expect(right).toHaveCount(0);
      await left.fill("1x");
      await left.press("Enter");
      await expect(right).toHaveCount(0);
      await left.fill("18");
      await left.press("Enter");
      await expect(right).toBeFocused();
      await page.keyboard.type("5");
      await expect(right).toBeFocused();
      await button("split.confirm").click();
      await expect(total).toHaveAccessibleName(`${copy("split.total")}: 18 + 5 =`);
      await expect(total).toBeFocused();
      await page.keyboard.type("23");
      await expect(total).toBeFocused();

      await button("split.back").click();
      await expect(right).toBeFocused();
      await expect(right).toHaveValue("5");
      await page.getByRole("button", { name: copy("split.editRow").replace("{row}", copy("split.left")) }).click();
      await expect(left).toBeFocused();
      await left.fill("19");
      await left.press("Enter");
      await expect(right).toHaveValue("5");
      await right.press("Enter");
      await expect(total).toHaveValue("");
      await expect(total).toHaveAccessibleName(`${copy("split.total")}: 19 + 5 =`);
      expect(fixture.phase()).toBe(1);
      await page.screenshot({ path: info.outputPath("split-edited-working.png"), fullPage: true });
      await total.fill("24");
      await button("split.submit").click();
      await expect(button("runner.retryRequest")).toBeVisible();
      await expect(page.getByRole("textbox")).toHaveCount(0);
      await expect(button("runner.reload")).toHaveCount(0);
      await button("runner.retryRequest").click();
      await expect(page.getByText(copy("runner.incorrect"), { exact: true })).toBeVisible();
      expect(fixture.phase()).toBe(2);
      await expect(page.getByText("80 : 4 = 20", { exact: true })).toHaveCount(0);
      await expect(page.getByText("96 : 4 = 24", { exact: true })).toHaveCount(0);

      await page.reload();
      await sideChooser(page, locale).resume.click();
      await expect(left).toBeFocused();
      await expect(left).toHaveValue("19");
      await expect(left).toHaveAccessibleDescription(`${copy("split.left")}: ${copy("split.hintPart")} ${checkAll}`);
      await expect(page.getByText("16 : 4 = 4", { exact: true })).toHaveCount(0);
      await page.screenshot({ path: info.outputPath("split-resumed-retry.png"), fullPage: true });
      await left.fill("20");
      await left.press("Enter");
      await expect(right).toHaveValue("5");
      if (!reveal) await right.fill("4");
      await right.press("Enter");
      await expect(total).toHaveValue("");
      await total.fill("24");
      await total.press("Enter");
      await expect(page.getByRole("textbox")).toHaveCount(0);
      const resolution = page.getByRole("status").filter({ hasText: copy(reveal ? "runner.reveal" : "runner.correct") });
      await expect(resolution).toBeFocused();
      await expect(resolution.getByText("96 : 4 = 24", { exact: true })).toBeVisible();
      await expect(page.getByText("96 : 4 = □", { exact: true })).toHaveCount(0);
      for (const equality of ["80 : 4 = 20", "16 : 4 = 4", "20 + 4 = 24"]) {
        await expect(resolution.getByRole("listitem").filter({ hasText: equality })).toBeVisible();
      }
      await expect(resolution).not.toContainText("16 : 4 = 5");
      await expect(resolution).not.toContainText("20 + 5 = 24");
      expect(fixture.phase()).toBe(3);
      await expect(page.getByText(copy("runner.count").replace("{done}", "1").replace("{left}", "11"))).toBeVisible();
      await page.screenshot({ path: info.outputPath("split-resolved-phone.png"), fullPage: true });
      if (locale === "de" && reveal) {
        await page.setViewportSize({ width: 820, height: 1180 });
        await page.screenshot({ path: info.outputPath("split-resolved-tablet.png"), fullPage: true });
      }
      await button("runner.continue").click();
      await expect(page.getByText(reviewLabel, { exact: true })).toBeVisible();
      await expect(source).toHaveCount(0);
      const review = page.getByRole("img", { name: "24 : 6" });
      await expect(review).toHaveAccessibleDescription(reviewLabel);
      await expect(page.getByRole("textbox", { name: copy("runner.answer") })).toBeFocused();
    });
  }
}
