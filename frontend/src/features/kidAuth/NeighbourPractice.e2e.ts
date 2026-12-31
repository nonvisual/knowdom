import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { launchSide, practiceHome, sideChooser } from "../../shared/practiceSlotsProof";

async function practice(page: Page, step: 100 | 1000) {
  const first = randomUUID();
  const next = randomUUID();
  const kid = randomUUID();
  const mission = {
    mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-17",
    status: "started", sequence: 1, blocks: [
      { topic_id: "A9", exercise_ids: [first] },
      { topic_id: "A2", exercise_ids: [next, ...Array.from({ length: 10 }, () => randomUUID())] },
    ],
  };
  const parameters = { kind: "neighbouring_multiples", version: 1, profile: "DE-BB-grade4.v1",
    topic_id: "A9", target: 8000, step };
  const key = `${8000 - step}|${8000 + step}`;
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
    json: { status: "unlocked", kid_id: kid, expires_at: new Date(Date.now() + 60_000).toISOString() },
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
    expect(route.request().postDataJSON()).toMatchObject({
      answer: phase === 1 ? `${8000 + step}|${8000 - step}` : `${8000 - 2 * step}|${8000 + step}`, phase,
    });
    const ordinal = phase++;
    attemptId = randomUUID();
    return route.fulfill({ status: 201, json: {
      attempt_id: attemptId, exercise_id: first, ordinal, verdict: "incorrect",
      reveal_answer: ordinal === 2 ? key : null, progress: progress(),
    } });
  });
  return () => phase;
}

for (const copy of [
  {
    locale: "en", flow: "F-013", step: 100,
    task: "Neighbouring hundreds of 8.000", lower: "Lower neighbour", upper: "Upper neighbour",
    submit: "Check answer", next: "Continue", answer: "The answer is: 7.900 · 8.100",
    hint: /If the number is already a multiple, go one step down and one up/,
  },
  {
    locale: "de", flow: "F-012", step: 1000,
    task: "Nachbartausender von 8.000", lower: "Kleinerer Nachbar", upper: "Größerer Nachbar",
    submit: "Antwort prüfen", next: "Weiter", answer: "Die Lösung lautet: 7.000 · 9.000",
    hint: /Ist die Zahl schon ein Vielfaches, gehe einen Schritt zurück und einen weiter/,
  },
] as const) {
  test(`independent neighbour fields, retry on reload and one resolved item in ${copy.locale} @${copy.flow}`, async ({
    page,
  }, testInfo) => {
    const phase = await practice(page, copy.step);
    await page.setViewportSize({ width: 375, height: 760 });
    await page.goto(`/kid?lang=${copy.locale}`);
    await launchSide(page, "fresh", copy.locale);
    await expect(page.getByText(copy.task, { exact: true })).toBeFocused();
    const lower = page.getByRole("textbox", { name: copy.lower });
    const upper = page.getByRole("textbox", { name: copy.upper });
    const submit = page.getByRole("button", { name: copy.submit });
    await upper.fill(String(8000 - copy.step));
    await submit.click();
    await expect(lower).toBeFocused();
    expect(phase()).toBe(1);
    await lower.fill("8,1");
    await submit.click();
    await expect(lower).toBeFocused();
    expect(phase()).toBe(1);
    await lower.fill(String(8000 + copy.step));
    await expect(upper).toHaveValue(String(8000 - copy.step));
    const artifact = copy.flow === "F-012" ? "mission" : "runner";
    await page.screenshot({ path: testInfo.outputPath(`${artifact}-neighbour-pair.png`), fullPage: true });

    await submit.click();
    const next = page.getByRole("button", { name: copy.next, exact: true });
    await expect(next).toBeVisible();
    await expect(page.getByText(copy.answer)).toHaveCount(0);
    await page.reload();
    await sideChooser(page, copy.locale).resume.click();
    await expect(page.getByText(copy.hint)).toBeVisible();
    await upper.fill(String(8000 + copy.step));
    await lower.fill(String(8000 - 2 * copy.step));
    await submit.click();
    await expect(page.getByRole("status").filter({ hasText: copy.answer })).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath(`${artifact}-neighbour-reveal.png`), fullPage: true });
    await next.click();
    await expect(page.getByRole("img", { name: "27 + 38" })).toBeFocused();
    await expect(page.getByRole("progressbar")).toHaveAttribute("value", "1");
  });
}
