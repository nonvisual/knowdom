import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";

const balance = 1_234_567_890_123;

async function practiceFixture(
  page: Page, amount: number | null, attemptStatus = 201, blank?: "first_addend" | "second_addend",
) {
  const topic = blank ? "A2" : "A4";
  const mission = {
    mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-15",
    status: "started", sequence: 1,
    blocks: [{ topic_id: topic, exercise_ids: Array.from({ length: 12 }, () => randomUUID()) }],
  };
  const prompt = {
    exercise_id: mission.blocks[0]!.exercise_ids[11], remaining: 1, phase: 1,
    parameters: blank
      ? { layout: "inline", operation: "addition", operands: [27, 43], blank_position: blank }
      : { layout: "column", operation: "addition", operands: [27, 38] },
  };
  const started = { status: "started", prompt, reward: null };
  const completed = {
    status: "completed", prompt: null,
    reward: amount === null ? null : { amount, balance_after: balance + amount },
  };
  let status = "ready";
  let reportStarted = false;
  let treasuryReads = 0;
  const writes: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/v1/kid/") && request.method() !== "GET") {
      writes.push(new URL(request.url()).pathname.split("/").at(-1) ?? "");
    }
  });
  await page.route("**/api/v1/kid/session", (route) => route.fulfill({
    json: { status: "unlocked", kid_id: mission.source_receipt_id, expires_at: new Date(Date.now() + 60_000).toISOString() },
  }));
  await page.route("**/api/v1/kid/practice", (route) => {
    const snapshotStatus = reportStarted ? "started" : status;
    return route.fulfill({
      json: {
        status: snapshotStatus,
        mission: snapshotStatus === "ready" ? null : { ...mission, status: snapshotStatus },
        available_mission_types: snapshotStatus === "ready" ? ["fresh"]
          : snapshotStatus === "completed" ? ["fresh", "reinforcement"] : [],
      },
    });
  });
  await page.route("**/api/v1/kid/treasury", (route) => {
    treasuryReads++;
    return route.fulfill({ json: { balance: status === "completed" ? balance + (amount ?? 0) : balance } });
  });
  await page.route("**/api/v1/kid/missions", (route) => {
    status = "started";
    return route.fulfill({ status: 201, json: mission });
  });
  await page.route("**/api/v1/kid/missions/*/progress", (route) => route.fulfill({
    json: status === "completed" ? completed : started,
  }));
  await page.route("**/api/v1/kid/missions/*/exercises/*/attempts", (route) => {
    const phase = prompt.phase;
    if (blank && phase === 1) {
      expect(route.request().postDataJSON()).toMatchObject({ answer: "17", phase });
      prompt.phase = 2;
      return route.fulfill({ status: 201, json: {
        attempt_id: randomUUID(), exercise_id: prompt.exercise_id, ordinal: phase, verdict: "incorrect",
        reveal_answer: null, progress: started,
      } });
    }
    expect(route.request().postDataJSON()).toMatchObject({ answer: blank ? "16" : "65", phase });
    status = "completed";
    return route.fulfill({ status: attemptStatus, json: {
      attempt_id: randomUUID(), exercise_id: prompt.exercise_id, ordinal: phase, verdict: "correct",
      reveal_answer: null, progress: completed,
    } });
  });
  return { writes, treasuryReads: () => treasuryReads, reportStarted: () => { reportStarted = true; } };
}

for (const [position, equation] of [["second_addend", "27 + □ = 43"], ["first_addend", "□ + 27 = 43"]] as const) {
test(`${position} practice uses the same number input through retry @F-013`, async ({ page }, testInfo) => {
  await practiceFixture(page, 10, 201, position);
  await page.goto("/kid?lang=en");
  await page.getByRole("button", { name: "Fresh work" }).click();
  const task = page.getByRole("img", { name: equation });
  await expect(task).toBeFocused();
  const answer = page.getByRole("textbox", { name: "Your answer" });
  const check = page.getByRole("button", { name: "Check answer" });
  await answer.fill("17");
  await check.click();
  await expect(page.getByRole("status")).toContainText("Not quite");
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(task).toBeVisible();
  await expect(page.getByText("What do you need to add to the number you can see to reach the total?")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath(`runner-${position}-retry.png`), fullPage: true });
  await answer.fill("16");
  await check.click();
  await expect(page.getByRole("status")).toContainText("Correct!");
});
}

const proofs = [
  {
    lang: "en", motion: "no-preference", amount: 10,
    home: "My kingdom", start: "Fresh work", title: "Arithmetic practice", answer: "Your answer",
    check: "Check answer", correct: "Correct!", next: "Continue", done: "Practice complete!",
    progress: "11 done · 1 left", earned: "Coins earned:", coins: "Coins:", total: "Coins in your kingdom:",
    lockedReview: "Finish a Fresh work mission to unlock review.",
    finishFirst: "Finish your current practice first.", resume: "Continue practice",
    reinforcement: "Reinforcement", again: "Practise again", back: "Back to the kingdom", lock: "Lock tablet",
  },
  {
    lang: "de", motion: "reduce", amount: 0,
    home: "Mein Königreich", start: "Neue Aufgaben", title: "Rechnen üben", answer: "Deine Antwort",
    check: "Antwort prüfen", correct: "Richtig!", next: "Weiter", done: "Übung geschafft!",
    progress: "11 geschafft · noch 1", earned: "Verdiente Münzen:", coins: "Münzen:", total: "Münzen im Königreich:",
    lockedReview: "Schließe eine Übung mit neuen Aufgaben ab.",
    finishFirst: "Mach zuerst deine laufende Übung fertig.", resume: "Weiterüben",
    reinforcement: "Wiederholung", again: "Noch mal üben", back: "Zurück zum Königreich", lock: "Tablet sperren",
  },
] as const;

const viewports = [{ width: 375, height: 760 }, { width: 820, height: 900 }];
for (const { proof, viewport } of proofs.flatMap((proof) => viewports.map((viewport) => ({ proof, viewport })))) {
  test(`kingdom to practice and back, ${proof.lang} at ${viewport.width}px @F-013`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ reducedMotion: proof.motion });
    const fixture = await practiceFixture(page, proof.amount);
    const formatter = new Intl.NumberFormat(proof.lang);
    const home = page.getByRole("heading", { name: proof.home });
    const start = page.getByRole("button", { name: proof.start });
    const screenshot = async (stage: string) => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`runner-${proof.lang}-${viewport.width}-${stage}.png`), fullPage: true });
    };

    await page.goto(`/kid?lang=${proof.lang}`);
    await expect(home).toBeFocused();
    await expect(page.getByText(`${proof.coins} ${formatter.format(balance)}`, { exact: true })).toBeVisible();
    await expect(start).toBeEnabled();
    const review = page.getByRole("button", { name: proof.reinforcement });
    await expect(review).toBeDisabled();
    await expect(review).toHaveAccessibleDescription(proof.lockedReview);
    await screenshot("kingdom");
    await page.keyboard.press("Tab");
    await expect(start).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(page.getByRole("heading", { name: proof.title })).toBeVisible();
    await expect(page.getByText(proof.progress)).toBeVisible();
    await expect(page.getByRole("progressbar")).toHaveAttribute("value", "11");
    await expect(page.getByRole("img", { name: "27 + 38" })).toBeFocused();
    const answer = page.getByRole("textbox", { name: proof.answer });
    await page.keyboard.press("Tab");
    await expect(answer).toBeFocused();
    await page.keyboard.type("65");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: proof.check })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Deutsch" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "English" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: proof.lock })).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Shift+Tab");
    await screenshot("prompt");
    await page.keyboard.press("Enter");
    await expect(page.getByText(proof.correct, { exact: true })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: proof.next, exact: true })).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(page.getByRole("heading", { name: proof.done })).toBeFocused();
    await expect(page.getByText(`${proof.earned} ${proof.amount}`, { exact: true })).toBeVisible();
    const after = formatter.format(balance + proof.amount);
    const total = page.getByText(`${proof.total} ${after}`, { exact: true }).locator("strong");
    await expect(total).toBeVisible();
    expect(await total.evaluate((number) =>
      number.getBoundingClientRect().height <= parseFloat(getComputedStyle(number).lineHeight) + 1)).toBe(true);
    if (proof.amount === 0) {
      await expect(page.getByText("Du hast diesmal keine Münzen verdient.")).toBeVisible();
      await expect(page.locator(".numeric-reward")).toHaveCount(0);
    } else {
      await expect(page.locator(".numeric-reward")).toHaveCSS("animation-name", "numeric-coin-reward");
    }
    await screenshot("completion");
    const readsBeforeReturn = fixture.treasuryReads();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: proof.again })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: proof.back })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(home).toBeFocused();
    await expect(page.getByText(`${proof.coins} ${after}`, { exact: true })).toBeVisible();
    await expect(start).toBeEnabled();
    await expect(review).toBeEnabled();
    expect(fixture.treasuryReads()).toBeGreaterThan(readsBeforeReturn);
    await screenshot("returned-home");

    await page.reload();
    await expect(page.getByText(`${proof.coins} ${after}`, { exact: true })).toBeVisible();
    await expect(page.locator(".numeric-reward")).toHaveCount(0);
    fixture.reportStarted();
    await page.reload();
    await expect(home).toBeFocused();
    const resume = page.getByRole("button", { name: proof.resume });
    await expect(resume).toBeEnabled();
    await expect(start).toBeDisabled();
    await expect(review).toBeDisabled();
    await expect(start).toHaveAccessibleDescription(proof.finishFirst);
    await expect(review).toHaveAccessibleDescription(proof.finishFirst);
    await page.keyboard.press("Tab");
    await expect(resume).toBeFocused();
    await screenshot("resume-home");
    expect(fixture.writes).toEqual(["missions", "attempts"]);
  });
}

for (const [amount, attemptStatus] of [[10, 201], [10, 200], [null, 201]] as const) {
  test(`saved completion stays readable without replay (reward ${amount}, HTTP ${attemptStatus}) @F-013`, async ({ page }, testInfo) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const fixture = await practiceFixture(page, amount, attemptStatus);
    await page.goto("/kid?lang=en");
    await page.getByRole("button", { name: "Fresh work" }).click();
    await page.getByRole("textbox", { name: "Your answer" }).fill("65");
    await page.getByRole("button", { name: "Check answer" }).click();
    await page.getByRole("button", { name: "Continue", exact: true }).click();
    if (amount !== null && attemptStatus === 201) {
      await expect(page.locator(".numeric-reward")).toHaveCSS("animation-name", "none");
      await page.screenshot({ path: testInfo.outputPath("runner-en-reduced-motion.png") });
    } else await expect(page.locator(".numeric-reward")).toHaveCount(0);

    // A home snapshot can race with completion elsewhere; resume must read the persisted result.
    fixture.reportStarted();
    await page.reload();
    await page.getByRole("button", { name: "Continue practice" }).click();
    await expect(page.getByRole("heading", { name: "Practice complete!" })).toBeVisible();
    await expect(page.locator(".numeric-reward")).toHaveCount(0);
    if (amount === null) {
      await expect(page.getByText("Coin details are unavailable for this practice.")).toBeVisible();
      await expect(page.getByText(/Coins earned:|Coins in your kingdom:|no coins this time/)).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath("runner-en-missing-reward.png") });
    } else {
      await expect(page.getByText("Coins earned: 10")).toBeVisible();
      await expect(page.getByText("Coins in your kingdom: 1,234,567,890,133")).toBeVisible();
    }
    expect(fixture.writes).toEqual(["missions", "attempts"]);
  });
}

for (const failRefresh of [false, true]) {
  test(`closed repeat replay reconciles home ${failRefresh ? "after retrying a failed read" : "directly"} @F-012`,
    async ({ page }) => {
      const fixture = await practiceFixture(page, 10);
      await page.goto("/kid?lang=en");
      await page.getByRole("button", { name: "Fresh work" }).click();
      await page.getByRole("textbox", { name: "Your answer" }).fill("65");
      await page.getByRole("button", { name: "Check answer" }).click();
      await page.getByRole("button", { name: "Continue", exact: true }).click();
      await expect(page.getByText("Coins earned: 10", { exact: true })).toBeVisible();

      const blocks = [{ topic_id: "A4", exercise_ids: Array.from({ length: 12 }, () => randomUUID()) }];
      const closed = {
        mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-15",
        sequence: 2, status: "completed", blocks,
      };
      const current = { ...closed, mission_id: randomUUID(), sequence: 3, status: "started" };
      const keys: string[] = [];
      await page.route("**/api/v1/kid/missions", (route) => {
        keys.push(route.request().headers()["idempotency-key"]);
        expect(route.request().postDataJSON()).toEqual({ mission_type: "reinforcement" });
        return keys.length === 1
          ? route.fulfill({ status: 201, json: null })
          : route.fulfill({ status: 200, json: closed });
      });
      const again = page.getByRole("button", { name: "Practise again" });
      await again.click();
      const choice = page.getByRole("button", { name: "Reinforcement" });
      await expect(page.getByRole("heading", { name: "My kingdom" })).toBeFocused();
      const fresh = page.getByRole("button", { name: "Fresh work" });
      await expect(fresh).toBeEnabled();
      await expect(choice).toBeEnabled();
      await expect(page.getByText("New worksheet practice starts at 10 coins, or 7 when mixed with review.")).toBeVisible();
      await expect(page.getByText("Review starts at 5 coins.")).toBeVisible();
      expect(keys).toEqual([]);
      await choice.click();
      const error = page.getByRole("alert");
      await expect(error).toHaveText("Practice could not be loaded. Try again.");
      await expect(fresh).toBeDisabled();

      const runnerReads: string[] = [];
      page.on("request", (request) => {
        const path = new URL(request.url()).pathname;
        if (path.endsWith("/progress")) runnerReads.push(path);
      });
      let practiceReads = 0;
      let treasuryReads = 0;
      await page.route("**/api/v1/kid/practice", (route) => ++practiceReads === 1 && failRefresh
        ? route.fulfill({ json: null })
        : route.fulfill({ json: { status: "started", mission: current, available_mission_types: [] } }));
      await page.route("**/api/v1/kid/treasury", (route) => {
        treasuryReads++;
        return route.fulfill({ json: { balance: 137 } });
      });
      await choice.click();
      const resume = page.getByRole("button", { name: "Continue practice" });
      if (failRefresh) {
        await expect(error).toHaveText("Practice could not be loaded. Try again.");
        await expect(page.getByText(/^Coins:/)).toHaveCount(0);
        await expect(resume).toHaveCount(0);
        await page.getByRole("button", { name: "Check for practice" }).click();
      }
      await expect(resume).toBeEnabled();
      await expect(page.getByText("Coins: 137", { exact: true })).toBeVisible();
      await expect(page.getByText(/^Coins earned:|^Coins in your kingdom:/)).toHaveCount(0);
      await expect(error).toHaveCount(0);
      expect({ practiceReads, treasuryReads }).toEqual(failRefresh
        ? { practiceReads: 2, treasuryReads: 2 } : { practiceReads: 1, treasuryReads: 1 });
      expect(runnerReads).toEqual([]);
      expect(keys[0]).toMatch(/^[a-f0-9-]{36}$/);
      expect(keys).toEqual([keys[0], keys[0]]);
      expect(fixture.writes).toEqual(["missions", "attempts", "missions", "missions"]);

      await page.route(`**/api/v1/kid/missions/${current.mission_id}/progress`, (route) => route.fulfill({
        json: {
          status: "started", reward: null,
          prompt: {
            exercise_id: blocks[0].exercise_ids[0], remaining: 12, phase: 1,
            parameters: { layout: "column", operation: "addition", operands: [27, 38] },
          },
        },
      }));
      await resume.click();
      await expect(page.getByRole("textbox", { name: "Your answer" })).toBeEditable();
      expect(runnerReads).toEqual([`/api/v1/kid/missions/${current.mission_id}/progress`]);
      expect(fixture.writes).toEqual(["missions", "attempts", "missions", "missions"]);
    });
}
