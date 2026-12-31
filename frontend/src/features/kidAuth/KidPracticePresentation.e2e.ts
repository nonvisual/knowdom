import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { proofMessage } from "../../shared/localeProof";
import { choiceCopy, emberReadout, launchSide, practiceHome, sideChooser, sideEmberPreview } from "../../shared/practiceSlotsProof";
import { fixtureValley } from "../../shared/fixtures/valley";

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
  await page.route("**/api/v1/kid/practice/home", (route) => {
    const snapshotStatus = reportStarted ? "started" : status;
    return route.fulfill({
      json: practiceHome({
        side: snapshotStatus === "ready" ? null : { ...mission, status: snapshotStatus },
        schools: snapshotStatus === "ready" ? ["fresh"]
          : snapshotStatus === "completed" ? ["fresh", "reinforcement"] : [],
        sideAward: amount === 0 ? 0 : snapshotStatus === "completed" ? (amount === 1 ? 1 : 3) : amount === 1 ? 1 : 5,
      }),
    });
  });
  await page.route("**/api/v1/kid/treasury", (route) => {
    treasuryReads++;
    return route.fulfill({ json: { balance: status === "completed" ? balance + (amount ?? 0) : balance } });
  });
  await page.route("**/api/v1/kid/kingdom/valley", (route) =>
    route.fulfill({ json: fixtureValley(balance + (status === "completed" ? (amount ?? 0) : 0), status === "completed" ? 1 : 0) }));
  await page.route("**/api/v1/kid/missions/side", (route) => {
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
  return { mission, writes, treasuryReads: () => treasuryReads, reportStarted: () => { reportStarted = true; } };
}

for (const [position, equation] of [["second_addend", "27 + □ = 43"], ["first_addend", "□ + 27 = 43"]] as const) {
test(`${position} practice uses the same number input through retry @F-013`, async ({ page }, testInfo) => {
  await practiceFixture(page, 5, 201, position);
  await page.goto("/kid?lang=en");
  await launchSide(page, "fresh");
  const task = page.getByRole("img", { name: equation });
  const answer = page.getByRole("textbox", { name: "Your answer" });
  const check = page.getByRole("button", { name: "Check answer" });
  await expect(answer).toBeFocused();
  await expect(answer).toHaveAccessibleDescription(equation);
  await page.keyboard.type("17");
  await check.click();
  await expect(page.getByRole("status")).toContainText("Not quite");
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(task).toBeVisible();
  await expect(answer).toBeFocused();
  await expect(page.getByText("What do you need to add to the number you can see to reach the total?")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath(`runner-${position}-retry.png`), fullPage: true });
  await answer.fill("16");
  await check.click();
  await expect(page.getByRole("status")).toContainText("Correct!");
});
}

const proofs = [
  {
    lang: "en", motion: "no-preference", amount: 5,
    home: "My kingdom", title: "Arithmetic practice", answer: "Your answer",
    check: "Check answer", correct: "Correct!", next: "Continue", done: "Practice complete!",
    progress: "11 done · 1 left",
    pause: "Take a break", finish: "Finish for today", lock: "Lock tablet",
  },
  {
    lang: "de", motion: "reduce", amount: 0,
    home: "Mein Königreich", title: "Rechnen üben", answer: "Deine Antwort",
    check: "Antwort prüfen", correct: "Richtig!", next: "Weiter", done: "Übung geschafft!",
    progress: "11 geschafft · noch 1",
    pause: "Pause machen", finish: "Für heute fertig", lock: "Tablet sperren",
  },
] as const;

const viewports = [{ width: 375, height: 760 }, { width: 820, height: 900 }];
for (const { proof, viewport } of proofs.flatMap((proof) => viewports.map((viewport) => ({ proof, viewport })))) {
  test(`kingdom to practice and back, ${proof.lang} at ${viewport.width}px @F-013`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ reducedMotion: proof.motion });
    const fixture = await practiceFixture(page, proof.amount);
    const home = page.getByRole("heading", { name: proof.home });
    const chooser = sideChooser(page, proof.lang);
    const screenshot = async (stage: string) => {
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await page.screenshot({ path: testInfo.outputPath(`runner-${proof.lang}-${viewport.width}-${stage}.png`), fullPage: true });
    };

    await page.goto(`/kid?lang=${proof.lang}`);
    await expect(home).toBeFocused();
    await expect(emberReadout(page, balance, proof.lang)).toBeVisible();
    await expect(chooser.open).toBeEnabled();
    await expect(chooser.review).toHaveCount(0);
    await screenshot("kingdom");
    await page.keyboard.press("Tab");
    await expect(chooser.open).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: choiceCopy[proof.lang].choose })).toBeFocused();
    await expect(chooser.review).toHaveCount(0);
    await screenshot("chooser");
    await page.keyboard.press("Tab");
    await expect(chooser.fresh).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(chooser.start).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(page.getByRole("heading", { name: proof.title })).toBeVisible();
    await expect(page.getByText(proof.progress)).toBeVisible();
    await expect(page.getByRole("progressbar")).toHaveAttribute("value", "11");
    const answer = page.getByRole("textbox", { name: proof.answer });
    await expect(answer).toBeFocused();
    await page.keyboard.type("65");
    await page.keyboard.press("Tab");
    const check = page.getByRole("button", { name: proof.check });
    const pause = page.getByRole("button", { name: proof.pause });
    await expect(check).toBeFocused();
    await expect(check).not.toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
    await expect(pause).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
    expect((await pause.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await page.keyboard.press("Tab");
    await expect(pause).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Deutsch" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "English" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: proof.lock })).toBeFocused();
    await page.keyboard.press("Shift+Tab");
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
    await expect(emberReadout(page, proof.amount, proof.lang, "runner.reward")).toBeVisible();
    const after = balance + proof.amount;
    const total = emberReadout(page, after, proof.lang, "runner.balance").locator("strong");
    await expect(total).toBeVisible();
    expect(await total.evaluate((number) =>
      number.getBoundingClientRect().height <= parseFloat(getComputedStyle(number).lineHeight) + 1)).toBe(true);
    if (proof.amount === 0) {
      await expect(page.getByText(proofMessage(proof.lang, "practice.capReached"), { exact: true })).toBeVisible();
      await expect(page.locator(".numeric-reward")).toHaveCount(0);
    } else {
      await expect(page.locator(".numeric-reward")).toHaveCSS("animation-name", "numeric-coin-reward");
    }
    await screenshot("completion");
    const readsBeforeReturn = fixture.treasuryReads();
    const finish = page.getByRole("button", { name: proof.finish });
    const visit = page.getByRole("button", { name: proofMessage(proof.lang, "kingdom.open"), exact: true });
    await expect(page.locator(".mission-completion").getByRole("button")).toHaveCount(2);
    await expect(chooser.open).toHaveCount(0);
    await page.keyboard.press("Tab");
    await expect(finish).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(visit).toBeFocused();
    await page.keyboard.press("Enter");
    const town = page.getByTestId("kingdom-town");
    await expect(town).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(town).toHaveCount(0);
    await expect(visit).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Enter");
    await expect(home).toBeFocused();
    await expect(emberReadout(page, after, proof.lang)).toBeVisible();
    await expect(chooser.open).toBeEnabled();
    await page.keyboard.press("Tab");
    await expect(chooser.open).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(chooser.fresh).toBeEnabled();
    await expect(chooser.review).toBeEnabled();
    await chooser.back.click();
    expect(fixture.treasuryReads()).toBeGreaterThan(readsBeforeReturn);
    await screenshot("returned-home");

    await page.reload();
    await expect(emberReadout(page, after, proof.lang)).toBeVisible();
    await expect(page.locator(".numeric-reward")).toHaveCount(0);
    fixture.reportStarted();
    await page.reload();
    await expect(home).toBeFocused();
    await expect(chooser.resume).toBeEnabled();
    await expect(chooser.open).toHaveCount(0);
    await expect(chooser.review).toHaveCount(0);
    await page.keyboard.press("Tab");
    await expect(chooser.resume).toBeFocused();
    await screenshot("resume-home");
    expect(fixture.writes).toEqual(["side", "attempts"]);
  });
}

// 15 was a valid committed award before the Ember policy. Replay must not recalculate it.
for (const [amount, attemptStatus] of [[5, 201], [1, 200], [15, 200], [null, 201]] as const) {
  test(`saved completion stays readable without replay (reward ${amount}, HTTP ${attemptStatus}) @F-013`, async ({ page }, testInfo) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const fixture = await practiceFixture(page, amount, attemptStatus);
    await page.goto("/kid?lang=en");
    await launchSide(page, "fresh");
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
    await sideChooser(page).resume.click();
    await expect(page.getByRole("heading", { name: "Practice complete!" })).toBeVisible();
    await expect(page.locator(".numeric-reward")).toHaveCount(0);
    if (amount === null) {
      await expect(page.getByText(proofMessage("en", "runner.missingReward"), { exact: true })).toBeVisible();
      await expect(page.getByText(/Dragon Embers earned:|Dragon Embers in your kingdom:/)).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath("runner-en-missing-reward.png") });
    } else {
      await expect(emberReadout(page, amount, "en", "runner.reward")).toBeVisible();
      await expect(emberReadout(page, balance + amount, "en", "runner.balance")).toBeVisible();
    }
    expect(fixture.writes).toEqual(["side", "attempts"]);
  });
}

for (const failRefresh of [false, true]) {
  test(`closed repeat replay reconciles home ${failRefresh ? "after retrying a failed read" : "directly"} @F-012`,
    async ({ page }) => {
      const fixture = await practiceFixture(page, 5);
      await page.goto("/kid?lang=en");
      await launchSide(page, "fresh");
      await page.getByRole("textbox", { name: "Your answer" }).fill("65");
      await page.getByRole("button", { name: "Check answer" }).click();
      await page.getByRole("button", { name: "Continue", exact: true }).click();
      await expect(emberReadout(page, 5, "en", "runner.reward")).toBeVisible();
      await expect(emberReadout(page, balance + 5, "en", "runner.balance")).toBeVisible();
      await page.getByRole("button", { name: "Finish for today" }).click();
      await expect(emberReadout(page, balance + 5)).toBeVisible();

      const blocks = [{ topic_id: "A4", exercise_ids: Array.from({ length: 12 }, () => randomUUID()) }];
      const closed = {
        mission_id: randomUUID(), source_receipt_id: randomUUID(), practice_date: "2026-12-15",
        sequence: 2, status: "completed", blocks,
      };
      const current = { ...closed, mission_id: randomUUID(), sequence: 3, status: "started" };
      const keys: string[] = [];
      await page.route("**/api/v1/kid/missions/side", (route) => {
        keys.push(route.request().headers()["idempotency-key"]);
        expect(route.request().postDataJSON()).toEqual({
          practice_date: closed.practice_date, latest_side_mission_id: fixture.mission.mission_id,
          selection: { mode: "worksheet", mission_type: "reinforcement" },
        });
        return keys.length === 1
          ? route.fulfill({ status: 201, json: null })
          : route.fulfill({ status: 200, json: closed });
      });
      const chooser = sideChooser(page);
      await chooser.open.click();
      await expect(page.getByRole("heading", { name: "Choose a side mission" })).toBeFocused();
      await expect(chooser.fresh).toBeEnabled();
      await expect(chooser.review).toBeEnabled();
      await expect(sideEmberPreview(page, 3)).toBeVisible();
      await chooser.review.check();
      await expect(sideEmberPreview(page, 3)).toBeVisible();
      expect(keys).toEqual([]);
      await chooser.start.click();
      const error = page.getByRole("alert");
      await expect(error).toHaveText("Practice could not be loaded. Try again.");
      await expect(chooser.fresh).toBeDisabled();

      const runnerReads: string[] = [];
      page.on("request", (request) => {
        const path = new URL(request.url()).pathname;
        if (path.endsWith("/progress")) runnerReads.push(path);
      });
      let practiceReads = 0;
      let treasuryReads = 0;
      await page.route("**/api/v1/kid/practice/home", (route) => ++practiceReads === 1 && failRefresh
        ? route.fulfill({ json: null })
        : route.fulfill({ json: practiceHome({ side: current }) }));
      await page.route("**/api/v1/kid/treasury", (route) => {
        treasuryReads++;
        return route.fulfill({ json: { balance: 137 } });
      });
      await page.getByRole("button", { name: "Send again" }).click();
      const { resume } = chooser;
      if (failRefresh) {
        await expect(page.getByRole("button", { name: "Check for practice" })).toBeVisible();
        await expect(error).toHaveText("Practice could not be loaded. Try again.");
        await expect(page.getByText(/^Dragon Embers:/)).toHaveCount(0);
        await expect(resume).toHaveCount(0);
        await page.getByRole("button", { name: "Check for practice" }).click();
      }
      await expect(resume).toBeEnabled();
      await expect(emberReadout(page, 137)).toBeVisible();
      await expect(page.getByText(/^Dragon Embers earned:|^Dragon Embers in your kingdom:/)).toHaveCount(0);
      await expect(error).toHaveCount(0);
      expect({ practiceReads, treasuryReads }).toEqual(failRefresh
        ? { practiceReads: 2, treasuryReads: 2 } : { practiceReads: 1, treasuryReads: 1 });
      expect(runnerReads).toEqual([]);
      expect(keys[0]).toMatch(/^[a-f0-9-]{36}$/);
      expect(keys).toEqual([keys[0], keys[0]]);
      expect(fixture.writes).toEqual(["side", "attempts", "side", "side"]);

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
      expect(fixture.writes).toEqual(["side", "attempts", "side", "side"]);
    });
}
