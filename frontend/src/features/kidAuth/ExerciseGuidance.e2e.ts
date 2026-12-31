import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import type { DailyHelp, NumericPrompt } from "../../api/numericMission";
import { expect, test } from "../../shared/browserProof";
import { launchSide, practiceHome } from "../../shared/practiceSlotsProof";
import { routeSession } from "./kidSessionProof";
import { kingdomSnapshot } from "./kingdomProof";

// Only the HTTP replies are scripted. The kid home, runner, API parsing,
// form submission and help/report rendering all run in the real browser.
async function practice(page: Page, slot: "main" | "side", topic: string, parameters: NumericPrompt["parameters"]) {
  const count = slot === "side" ? 12 : 6;
  const exerciseIds = Array.from({ length: count }, () => randomUUID());
  const [exerciseId, nextId] = exerciseIds;
  const mission = {
    mission_id: randomUUID(), source_receipt_id: slot === "side" ? randomUUID() : null,
    practice_date: "2026-12-17", status: "started", sequence: 1,
    blocks: [{ topic_id: topic, exercise_ids: exerciseIds }],
  };
  let started = false;
  await routeSession(page);
  await page.route("**/api/v1/kid/kingdom", (route) => route.fulfill({ json: kingdomSnapshot(100) }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route("**/api/v1/kid/practice/home", (route) => route.fulfill({
    json: practiceHome(slot === "main"
      ? { day: mission.practice_date, mainStatus: started ? "started" : "ready", main: started ? mission : null }
      : { day: mission.practice_date, schools: started ? [] : ["fresh"], side: started ? mission : null }),
  }));
  await page.route(`**/api/v1/kid/missions/${slot}`, (route) => {
    started = true;
    return route.fulfill({ status: 201, json: mission });
  });
  const path = `**/api/v1/kid/missions/${mission.mission_id}`;
  const exercise = `${path}/exercises/${exerciseId}`;
  const startedProgress = (phase: 1 | 2, guidance?: DailyHelp) => ({
    status: "started", reward: null,
    prompt: { exercise_id: exerciseId, phase, parameters, remaining: count, guidance, assistance: guidance?.kind },
  });
  return { path, exercise, exerciseId, nextId, startedProgress };
}

for (const copy of [
  {
    locale: "en", main: "Start main mission", resume: "Continue main mission",
    ask: "Give me a hint", show: "Show me an example", compare: "Compare 8.764 and 8.647",
    less: "Less than", equal: "Equal to", firstVerdict: /Not quite/, next: "Continue",
    report: "Something wrong?", wording: "The question was confusing.", send: "Send report",
    sent: "Report sent. You can keep practicing.",
    quotient: "Your answer", remainder: "Remainder (enter 0 if none)", submit: "Check answer",
    divisionHint: /Multiply back and add the remainder/,
  },
  {
    locale: "de", main: "Hauptmission starten", resume: "Hauptmission fortsetzen",
    ask: "Gib mir einen Tipp", show: "Zeig mir ein Beispiel", compare: "Vergleiche 8.764 und 8.647",
    less: "Kleiner als", equal: "Gleich", firstVerdict: /Noch nicht ganz/, next: "Weiter",
    report: "Stimmt etwas nicht?", wording: "Die Aufgabe war schwer zu verstehen.", send: "Meldung senden",
    sent: "Meldung gesendet. Du kannst weiterüben.",
    quotient: "Deine Antwort", remainder: "Rest (ohne Rest 0 eingeben)", submit: "Antwort prüfen",
    divisionHint: /Rechne mal und zähle den Rest dazu/,
  },
] as const) {
  test(`comparison help stays separate from the question and survives resume (${copy.locale}) @F-013`, async ({ page }) => {
    const { path, exercise, exerciseId, startedProgress } = await practice(page, "main", "A9", {
      kind: "compare_natural", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9",
      left: 8764, right: 8647, interaction: { kind: "single_choice", choices: ["<", "=", ">"] },
    });
    const hint: DailyHelp = { kind: "hint", facts: [], guide: { skill: "comparison", example: null } };
    const example: DailyHelp = { kind: "example", facts: [], guide: { skill: "comparison", example: [42, 47, -1] } };
    let guidance: DailyHelp | undefined;
    let phase: 1 | 2 = 1;
    await page.route(`${path}/progress`, (route) => route.fulfill({ json: startedProgress(phase, guidance) }));
    await page.route(`${exercise}/help`, (route) => {
      const help = guidance ? example : hint;
      expect(route.request().postDataJSON()).toEqual({ kind: help.kind });
      guidance = help;
      return route.fulfill({ json: { ...help, progress: startedProgress(1, help) } });
    });
    const attemptId = randomUUID();
    await page.route(`${exercise}/attempts`, (route) => {
      expect(route.request().postDataJSON()).toMatchObject({ answer: "=", phase: 1 });
      phase = 2;
      return route.fulfill({ status: 201, json: {
        attempt_id: attemptId, exercise_id: exerciseId, ordinal: 1, verdict: "incorrect",
        reveal_answer: null, progress: startedProgress(phase, guidance),
      } });
    });
    await page.route(`${path}/attempts/${attemptId}/dispute`, (route) => {
      expect(route.request().postDataJSON()).toEqual({ reason: "wording" });
      return route.fulfill({ status: 201, json: { dispute_id: randomUUID() } });
    });

    await page.goto(`/kid?lang=${copy.locale}`);
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const question = page.getByRole("img", { name: copy.compare, exact: true });
    const worked = page.getByText("42 < 47", { exact: true });
    const welcome = page.locator(".mission-welcome");
    await expect(welcome.locator("li")).toHaveCount(3);
    await expect(welcome).toContainText(copy.locale === "de" ? "Drachenglut" : "Dragon Embers");
    await button(copy.main).click();
    await expect(page.getByText(/Like your worksheet|Wie auf deinem Arbeitsblatt/)).toHaveCount(0);
    await expect(question).toBeVisible();
    await button(copy.ask).click();
    await expect(button(copy.show)).toBeEnabled();
    await expect(worked).toHaveCount(0);
    await button(copy.show).click();
    await expect(worked).toBeVisible();
    await expect(question).toBeVisible();
    await expect(button(copy.less)).toBeEnabled();

    await page.reload();
    await button(copy.resume).click();
    await expect(worked).toBeVisible();
    await expect(question).toBeVisible();
    await button(copy.equal).click();
    await expect(page.getByRole("status")).toContainText(copy.firstVerdict);
    await page.getByText(copy.report, { exact: true }).click();
    await page.getByLabel(copy.wording).check();
    await button(copy.send).click();
    await expect(page.getByText(copy.sent)).toBeVisible();
    await button(copy.next).click();
    await expect(question).toBeVisible();
    await expect(button(copy.equal)).toBeEnabled();
  });

  test(`worksheet division retries and reveals the quotient with its remainder (${copy.locale}) @F-013`, async ({ page }) => {
    const { path, exercise, exerciseId, nextId, startedProgress } = await practice(page, "side", "A3", {
      layout: "inline", operation: "division", operands: [58, 7], blank_position: "result",
    });
    let phase: 1 | 2 = 1;
    await page.route(`${path}/progress`, (route) => route.fulfill({ json: startedProgress(phase) }));
    await page.route(`${exercise}/attempts`, (route) => {
      expect(route.request().postDataJSON()).toMatchObject({ answer: phase === 1 ? "8R0" : "7R2", phase });
      const ordinal = phase;
      phase = 2;
      return route.fulfill({ status: 201, json: {
        attempt_id: randomUUID(), exercise_id: exerciseId, ordinal, verdict: "incorrect",
        reveal_answer: ordinal === 2 ? "8R2" : null,
        progress: ordinal === 1 ? startedProgress(2) : {
          status: "started", reward: null,
          prompt: { ...startedProgress(1).prompt, exercise_id: nextId, remaining: 11,
            parameters: { layout: "inline", operation: "division", topic_id: "A3", operands: [13, 3] } },
        },
      } });
    });

    await page.goto(`/kid?lang=${copy.locale}`);
    await launchSide(page, "fresh", copy.locale);
    const question = page.getByRole("img", { name: "58 : 7", exact: true });
    const quotient = page.getByRole("textbox", { name: copy.quotient });
    const remainder = page.getByRole("textbox", { name: copy.remainder });
    const submit = page.getByRole("button", { name: copy.submit, exact: true });
    const revealed = page.getByRole("status").filter({ hasText: "8 R 2" });
    await expect(question).toBeVisible();
    await expect(quotient).toBeFocused();
    await page.keyboard.type("8");
    await page.keyboard.press("Tab");
    await expect(remainder).toBeFocused();
    await page.keyboard.type("0");
    await expect(remainder).toBeFocused();
    await submit.click();
    await expect(page.getByRole("status")).toContainText(copy.firstVerdict);
    await expect(revealed).toHaveCount(0);
    const next = page.getByRole("button", { name: copy.next, exact: true });
    await next.click();
    await expect(page.getByText(copy.divisionHint)).toBeVisible();
    await expect(question).toBeVisible();
    await expect(quotient).toBeFocused();
    await quotient.fill("7");
    await remainder.fill("2");
    await submit.click();
    await expect(revealed).toBeFocused();
    await expect(quotient).toHaveCount(0);
    await next.click();
    await expect(page.getByRole("img", { name: "13 : 3", exact: true })).toBeVisible();
    await expect(quotient).toBeFocused();
  });
}
