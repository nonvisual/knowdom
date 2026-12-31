import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import type { DailyHelp } from "../../api/numericMission";
import { expect, test } from "../../shared/browserProof";
import { launchSide, practiceHome, sideChooser } from "../../shared/practiceSlotsProof";
import { routeQuietValley } from "./kidSessionProof";

// Script only HTTP; exercise rendering, validation and request serialization are real.
async function practice(page: Page, step: 10 | 100 | 1000) {
  const first = randomUUID();
  const next = randomUUID();
  const kid = randomUUID();
  const main = step === 10;
  await routeQuietValley(page, { balance: 100, turn: 1 });
  const total = main ? 6 : 12;
  const mission = {
    mission_id: randomUUID(), source_receipt_id: main ? null : randomUUID(), practice_date: "2026-12-17",
    status: "started", sequence: 1, blocks: [
      { topic_id: "A9", exercise_ids: [first] },
      { topic_id: "A2", exercise_ids: [next, ...Array.from({ length: total - 2 }, () => randomUUID())] },
    ],
  };
  const parameters = { kind: "neighbouring_multiples", version: 1, profile: "DE-BB-grade4.v1",
    topic_id: "A9", target: 8000, step };
  const key = `${8000 - step}|${8000 + step}`;
  let started = false;
  let phase = 1;
  let attemptId = "";
  let guidance: DailyHelp | undefined;
  const progress = () => ({
    status: "started", reward: null,
    prompt: phase <= 2 ? {
      exercise_id: first, phase, remaining: total, parameters, guidance, assistance: guidance?.kind,
    } : {
      exercise_id: next, phase: 1, remaining: total - 1,
      parameters: { layout: "inline", operation: "addition", operands: [27, 38] },
    },
  });
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({
    json: { status: "unlocked", kid_id: kid, expires_at: new Date(Date.now() + 60_000).toISOString() },
  }));
  await page.route("**/api/v1/kid/practice/home", (route) => route.fulfill({
    json: practiceHome(main
      ? { day: mission.practice_date, main: started ? mission : null, mainStatus: started ? "started" : "ready" }
      : { day: mission.practice_date, side: started ? mission : null, schools: started ? [] : ["fresh"] }),
  }));
  await page.route("**/api/v1/kid/treasury", (route) => route.fulfill({ json: { balance: 100 } }));
  await page.route(`**/api/v1/kid/missions/${main ? "main" : "side"}`, (route) => {
    started = true;
    return route.fulfill({ status: 201, json: mission });
  });
  await page.route(`**/missions/${mission.mission_id}/progress`, (route) => route.fulfill({ json: progress() }));
  if (main) await page.route(`**/exercises/${first}/help`, (route) => {
    expect(route.request().postDataJSON()).toEqual({ kind: "hint" });
    guidance = { kind: "hint", facts: [], guide: { skill: "tens", example: null } };
    return route.fulfill({ json: { ...guidance, progress: progress() } });
  });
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
    locale: "en", flow: "F-013", step: 10,
    task: "Neighbouring tens of 8.000", lower: "Lower neighbour", upper: "Upper neighbour",
    submit: "Check answer", next: "Continue", answer: "The answer is: 7.990 · 8.010",
    hint: /If the number is already a multiple, go one step down and one up/,
  },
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
  test(`neighbour fields for step ${copy.step}, retry on reload and one resolved item in ${copy.locale} @${copy.flow}`, async ({
    page,
  }, testInfo) => {
    const phase = await practice(page, copy.step);
    await page.setViewportSize({ width: 320, height: 760 });
    await page.goto(`/kid?lang=${copy.locale}`);
    if (copy.step === 10) {
      await expect(page.locator(".mission-preview-note")).toBeVisible();
      await expect(page.locator(".mission-welcome")).toHaveCount(0);
      await page.getByRole("button", { name: "Start main mission" }).click();
    } else await launchSide(page, "fresh", copy.locale);
    const lower = page.getByRole("textbox", { name: copy.lower });
    const upper = page.getByRole("textbox", { name: copy.upper });
    const submit = page.getByRole("button", { name: copy.submit });
    await expect(lower).toBeVisible();
    await expect(upper).toBeVisible();
    const left = (await lower.boundingBox())!;
    const right = (await upper.boundingBox())!;
    expect(Math.abs(left.y - right.y)).toBeLessThan(1);
    const given = (await page.getByText("8.000", { exact: true }).boundingBox())!;
    expect(left.x + left.width).toBeLessThan(given.x);
    expect(given.x + given.width).toBeLessThan(right.x);
    expect(given.y + given.height / 2).toBeCloseTo(left.y + left.height / 2, 0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

    await expect(lower).toBeFocused();
    await expect(lower).toHaveAccessibleDescription(copy.task);
    await page.keyboard.press("Tab");
    await expect(upper).toBeFocused();
    await page.keyboard.type(String(8000 - copy.step));
    await expect(upper).toBeFocused();
    if (copy.step === 10) {
      const help = page.getByRole("button", { name: "Give me a hint", exact: true });
      // The start button can leave the pointer over Help on a narrow screen.
      await page.mouse.move(0, 0);
      await expect(help).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
      await help.click();
      await expect(page.getByRole("status").filter({ hasText: "Set the ones digit to zero." })).toBeFocused();
      await expect(upper).toHaveValue("7990");
    }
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
    if (copy.step === 10) await page.getByRole("button", { name: "Continue main mission" }).click();
    else await sideChooser(page, copy.locale).resume.click();
    await expect(lower).toBeFocused();
    await expect(page.getByText(copy.hint)).toBeVisible();
    await upper.fill(String(8000 + copy.step));
    await lower.fill(String(8000 - 2 * copy.step));
    await submit.click();
    await expect(page.getByRole("status").filter({ hasText: copy.answer })).toBeFocused();
    await page.screenshot({ path: testInfo.outputPath(`${artifact}-neighbour-reveal.png`), fullPage: true });
    await next.click();
    const answer = page.getByRole("textbox");
    await expect(answer).toBeFocused();
    await expect(answer).toHaveAccessibleDescription("27 + 38");
    await expect(page.getByRole("progressbar")).toHaveAttribute("value", "1");
  });
}
