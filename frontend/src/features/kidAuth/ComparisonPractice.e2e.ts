import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { launchSide, practiceHome, sideChooser } from "../../shared/practiceSlotsProof";
import { routeQuietValley } from "./kidSessionProof";

async function comparisonFixture(page: Page) {
  await routeQuietValley(page);
  const first = randomUUID();
  const next = randomUUID();
  const mission = {
    mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-17",
    status: "started", sequence: 1, blocks: [
      { topic_id: "A9", exercise_ids: [first] },
      { topic_id: "A2", exercise_ids: [next, ...Array.from({ length: 6 }, () => randomUUID())] },
      ...["A3", "A4", "A5", "A6"].map((topic_id) => ({ topic_id, exercise_ids: [randomUUID()] })),
    ],
  };
  const parameters = {
    kind: "compare_natural", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9",
    left: 8764, right: 8647, interaction: { kind: "single_choice", choices: ["<", "=", ">"] },
  };
  let started = false;
  let phase = 1;
  let attemptId = "";
  const progress = () => ({
    status: "started", reward: null,
    prompt: phase <= 2 ? { exercise_id: first, phase, remaining: 12, parameters } : {
      exercise_id: next, phase: 1, remaining: 11,
      parameters: { layout: "inline", operation: "addition", operands: [27, 38] },
    },
  });
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({
    json: { status: "unlocked", kid_id: mission.source_receipt_id, expires_at: new Date(Date.now() + 60_000).toISOString() },
  }));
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
    expect(route.request().postDataJSON()).toMatchObject({ answer: phase === 1 ? "<" : "=", phase });
    const ordinal = phase++;
    attemptId = randomUUID();
    return route.fulfill({ status: 201, json: {
      attempt_id: attemptId, exercise_id: first, ordinal, verdict: "incorrect",
      reveal_answer: ordinal === 2 ? ">" : null, progress: progress(),
    } });
  });
  await page.route("**/attempts/*/dispute", (route) => {
    expect(route.request().url()).toContain(`/attempts/${attemptId}/dispute`);
    expect(route.request().postDataJSON()).toEqual({ reason: "answer" });
    return route.fulfill({ status: 201, json: { dispute_id: randomUUID() } });
  });
}

for (const copy of [
  {
    locale: "en", group: "Choose a comparison sign",
    less: "Less than", equal: "Equal to", greater: "Greater than", compare: "Compare 8.764 and 8.647",
    hint: /Start with the biggest place value/, reveal: /The answer is: >/, next: "Continue",
    report: "Something wrong?", reason: "I think my answer was correct.", send: "Send report",
    sent: "Report sent. You can keep practicing.",
  },
  {
    locale: "de", group: "Wähle ein Vergleichszeichen",
    less: "Kleiner als", equal: "Gleich", greater: "Größer als", compare: "Vergleiche 8.764 und 8.647",
    hint: /Beginne mit dem größten Stellenwert/, reveal: /Die Lösung lautet: >/, next: "Weiter",
    report: "Stimmt etwas nicht?", reason: "Ich glaube, meine Antwort war richtig.", send: "Meldung senden",
    sent: "Meldung gesendet. Du kannst weiterüben.",
  },
] as const) {
  test(`comparison choices, resumed hint and reveal in ${copy.locale} @F-013`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 375, height: 760 });
    await comparisonFixture(page);
    await page.goto(`/kid?lang=${copy.locale}`);
    await launchSide(page, "fresh", copy.locale);
    await expect(page.getByRole("img", { name: copy.compare })).toBeFocused();
    const choices = page.getByRole("group", { name: copy.group });
    await expect(choices.getByRole("button", { name: copy.less })).toHaveText("<");
    await expect(choices.getByRole("button", { name: copy.equal })).toHaveText("=");
    await expect(choices.getByRole("button", { name: copy.greater })).toHaveText(">");
    await expect(page.getByRole("textbox")).toHaveCount(0);
    await page.screenshot({ path: testInfo.outputPath("runner-comparison-prompt.png"), fullPage: true });

    await page.keyboard.press("Tab");
    await expect(choices.getByRole("button", { name: copy.less })).toBeFocused();
    await page.keyboard.press("Enter");
    const next = page.getByRole("button", { name: copy.next, exact: true });
    await expect(next).toBeVisible();
    await expect(page.getByText(copy.reveal)).toHaveCount(0);
    await page.reload();
    await sideChooser(page, copy.locale).resume.click();
    await expect(page.getByText(copy.hint)).toBeVisible();
    await expect(page.getByRole("img", { name: copy.compare })).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath("runner-comparison-retry.png"), fullPage: true });
    await choices.getByRole("button", { name: copy.equal }).click();
    await expect(page.getByRole("status").filter({ hasText: copy.reveal })).toBeFocused();
    await expect(choices).toHaveCount(0);
    await page.screenshot({ path: testInfo.outputPath("runner-comparison-reveal.png"), fullPage: true });
    await page.getByText(copy.report, { exact: true }).click();
    await page.getByLabel(copy.reason).check();
    await page.getByRole("button", { name: copy.send }).click();
    await expect(page.getByText(copy.sent)).toBeVisible();
    await next.click();
    const input = page.getByRole("textbox");
    await expect(input).toBeFocused();
    await expect(input).toHaveAccessibleDescription("27 + 38");
  });
}
