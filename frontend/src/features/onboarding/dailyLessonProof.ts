import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { pairTablet } from "../../shared/pairTabletProof";
import { emberReadout, launchSide, sideChooser, sideEmberPreview } from "../../shared/practiceSlotsProof";

import { answer, checkGuide, visibleSkill, visibleTask } from "./curriculumProof";

const mentalCopy = {
  addition: [/Add .+ a part at a time|You can use .+ in one step/, /Zähle .+ in Teilen dazu|in einem Schritt rechnen/,
    /\d+ \+ \d+ = \d+/],
  subtraction: [/Take away .+ a part at a time|You can use .+ in one step/, /Ziehe .+ in Teilen ab|in einem Schritt rechnen/,
    /\d+ − \d+ = \d+/],
  tens: [/Set the ones digit to zero/, /Setze die Einerstelle auf null/, /Add 10 for the upper neighbour|Go down 10 to/],
} as const;

async function proveMentalGuide(kid: Page, skill: keyof typeof mentalCopy, info: TestInfo) {
  const savedTask = await visibleTask(kid);
  await checkGuide(kid, skill);
  const coaching = kid.locator(".kid-mission-resume[role=status]");
  const [english, german, worked] = mentalCopy[skill];
  await expect(coaching).toContainText(english);
  await expect(coaching).toContainText(worked);
  await kid.screenshot({ path: info.outputPath(`daily-mental-${skill}-en.png`), fullPage: true });
  await kid.getByRole("button", { name: "Deutsch" }).click();
  await expect(coaching).toContainText(german);
  if (skill === "tens") await expect(kid.locator(".numeric-calculation")).toContainText("Nachbarzehner");
  await kid.screenshot({ path: info.outputPath(`daily-mental-${skill}-de.png`), fullPage: true });
  await kid.getByRole("button", { name: "English" }).click();
  if (skill === "subtraction") {
    await kid.getByRole("button", { name: "Take a break" }).click();
    await kid.reload();
    await kid.getByRole("button", { name: "Continue main mission" }).click();
    expect(await visibleTask(kid)).toBe(savedTask);
    await expect(coaching).toContainText(worked);
    await expect(kid.getByRole("button", { name: "Show me an example" })).toHaveCount(0);
  }
}

function nextStart(kid: Page, slot: "main" | "side") {
  return kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith(`/kid/missions/${slot}`));
}

async function recoverExtraStart(kid: Page) {
  let committed: unknown;
  // The actual server commits. Only the first browser response is made unusable.
  await kid.route("**/kid/missions/side", async (route) => {
    const response = await route.fetch();
    committed = await response.json();
    await route.fulfill({ response, json: null });
  }, { times: 1 });
  const first = nextStart(kid, "side");
  await launchSide(kid, "mix", "en", 10);
  const created = await first;
  expect(created.status()).toBe(201);
  expect(created.request().postDataJSON()).toEqual({
    practice_date: expect.any(String), latest_side_mission_id: null, selection: { mode: "mixed", minutes: 10 },
  });
  expect(committed).toMatchObject({ sequence: 2, status: "started", source_receipt_id: null });
  await expect(kid.getByRole("alert")).toBeVisible();
  const replay = nextStart(kid, "side");
  await kid.getByRole("button", { name: "Send again" }).click();
  const saved = await replay;
  expect(saved.status()).toBe(200);
  expect(saved.request().headers()["idempotency-key"]).toBe(created.request().headers()["idempotency-key"]);
  expect(await saved.json()).toEqual(committed);
  return (committed as { mission_id: string }).mission_id;
}

async function proveExtraRound(kid: Page, dailyFacts: string[], info: TestInfo) {
  const chooser = sideChooser(kid);
  const done = kid.getByText(/Done for today!/);
  const task = kid.locator(".numeric-calculation");
  const sideId = await recoverExtraStart(kid);
  await expect(task).toBeVisible();
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  const first = await task.getAttribute("aria-label");
  await answer(kid, false);
  await kid.getByRole("button", { name: "Take a break" }).click();
  await kid.reload();
  await expect(done).toBeVisible();
  await expect(chooser.open).toHaveCount(0);
  await expect(kid.getByText("Questions left: 12")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("extra-paused.png") });
  const restored = kid.waitForResponse((response) => response.url().endsWith(`/${sideId}/progress`));
  await chooser.resume.click();
  expect(await (await restored).json()).toMatchObject({ prompt: { phase: 2, assistance: "hint" } });
  await expect(task).toHaveAttribute("aria-label", first ?? "");
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  await expect(kid.getByText(/^\d+ · \d+ = \d+$/)).toHaveCount(1);
  await expect(kid.getByLabel("Your answer", { exact: true })).toHaveValue("");
  const extraFacts = [(await answer(kid, true)).fact];
  for (let step = 1; step < 12; step++) extraFacts.push((await answer(kid, true)).fact);
  expect(new Set(extraFacts).size).toBe(12);
  expect(extraFacts.filter((fact) => dailyFacts.includes(fact))).toEqual([]);
  await expect(done).toBeVisible();
  await expect(emberReadout(kid, 5, "en", "runner.reward")).toBeVisible();
  await expect(chooser.open).toHaveCount(0);
  await kid.screenshot({ path: info.outputPath("extra-complete.png") });
  await kid.getByRole("button", { name: "Finish for today" }).click();
  await expect(chooser.open).toBeEnabled();
  return sideId;
}

async function checkParentResult(page: Page, guidedTask: string, info: TestInfo) {
  await page.bringToFront();
  await page.getByRole("button", { name: "Dashboard" }).click();
  const result = page.getByRole("region", { name: "Last completed daily lesson" });
  await expect(result.getByRole("definition")).toHaveText(["4", "6", "2"]);
  await result.screenshot({ path: info.outputPath("daily-result.png") });
  await page.getByRole("button", { name: /All sessions/ }).click();
  const sessions = page.getByRole("button", { name: /12 of 12 exercises completed/ });
  await expect(sessions).toHaveCount(2);
  await sessions.first().click();
  await expect(sessions.first().locator("..")).toContainText("A bit of everything · 10 minutes");
  await expect(sessions.first().locator("..").getByRole("definition")).toHaveText(["11", "0", "1", "0"]);
  await page.screenshot({ path: info.outputPath("extra-parent-history.png"), fullPage: true });
  await sessions.last().click();
  const daily = sessions.last().locator("..");
  await expect(daily.getByText("Main mission")).toBeVisible();
  for (const skill of ["Addition", "Subtraction", "Neighbouring tens"]) {
    await expect(daily.locator(".parent-row strong").filter({ hasText: new RegExp(`^${skill}$`) })).toBeVisible();
  }
  await expect(daily.getByRole("definition")).toHaveText(["4", "1", "5", "2"]);
  const guided = daily.getByRole("listitem").filter({ has: page.getByText(guidedTask, { exact: true }) });
  await expect(guided.getByText("Hint shown", { exact: true })).toBeVisible();
  await expect(daily.getByText("Worked example shown", { exact: true }).first()).toBeVisible();
  await page.screenshot({ path: info.outputPath("daily-recovery-parent-history.png"), fullPage: true });
  await page.getByRole("button", { name: "Settings" }).click();
  await page.getByRole("button", { name: "Deutsch" }).click();
  await page.getByRole("button", { name: "Übungsverlauf" }).click();
  const germanDaily = page.getByRole("button", { name: /12 von 12 Aufgaben abgeschlossen/ }).last();
  await germanDaily.click();
  const germanGuide = germanDaily.locator("..").getByRole("listitem")
    .filter({ has: page.getByText(guidedTask, { exact: true }) });
  await expect(germanGuide.getByText("Tipp angezeigt", { exact: true })).toBeVisible();
  await expect(page.getByText("Rechenbeispiel angezeigt", { exact: true }).first()).toBeVisible();
  await page.screenshot({ path: info.outputPath("daily-recovery-parent-history-de.png"), fullPage: true });
}

async function editRoutine(page: Page, day: string, scheduled: boolean, minutes: string) {
  await page.getByRole("button", { name: "Settings" }).click();
  const routine = page.getByRole("region", { name: "Practice routine" });
  await routine.getByRole("checkbox", { name: day, exact: true }).setChecked(scheduled);
  if (minutes === "15") await routine.getByLabel("Time available per practice day (minutes)").fill("15");
  await routine.getByLabel("Practice length").selectOption(minutes);
  await routine.getByRole("button", { name: "Save practice routine" }).click();
  await expect(routine.getByRole("status")).toHaveText("Practice routine saved.");
}

async function showDayOff(page: Page, kid: Page, info: TestInfo) {
  const home = kid.waitForResponse((response) => response.url().endsWith("/kid/practice/home"));
  await kid.getByRole("button", { name: "Check for practice" }).click();
  const { practice_date: date } = await (await home).json();
  const day = new Intl.DateTimeFormat("en", { timeZone: "UTC", weekday: "long" }).format(new Date(date));
  await editRoutine(page, day, false, "5");
  await kid.reload();
  await expect(kid.getByText("No practice is planned for today.")).toBeVisible();
  const chooser = sideChooser(kid);
  await chooser.open.click();
  await expect(kid.getByText("About 5 min.")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-day-off-en.png") });
  await kid.getByRole("button", { name: "Deutsch" }).click();
  await expect(sideChooser(kid, "de").start).toBeVisible();
  await expect(kid.getByText("Etwa 5 Min.")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-day-off-de.png") });
  await kid.getByRole("button", { name: "English" }).click();
  await editRoutine(page, day, true, "10");
  await kid.reload();
  await expect(kid.getByText("About 10 min.")).toBeVisible();
  return day;
}

async function proveAutomaticRecovery(kid: Page, info: TestInfo) {
  const stuck = await visibleTask(kid);
  const aid = kid.locator(".kid-mission-resume[role=status]");
  await expect(kid.getByText("9 done · 3 left")).toBeVisible();
  await answer(kid, false);
  const revealed = await answer(kid, false);
  const guided = await visibleTask(kid);
  expect(visibleSkill(guided)).toBe(revealed.skill);
  expect(guided).not.toBe(stuck);
  await expect(aid).toBeVisible();
  await expect(kid.getByText("Try an easier question with a little help.")).toBeVisible();
  await expect(kid.getByText("10 done · 2 left")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-recovery-guided.png"), fullPage: true });

  await kid.getByRole("button", { name: "Take a break" }).click();
  await kid.reload();
  await kid.getByRole("button", { name: "Continue main mission" }).click();
  expect(await visibleTask(kid)).toBe(guided);
  await expect(aid).toBeVisible();
  const assisted = await answer(kid);

  const fresh = await visibleTask(kid);
  expect(visibleSkill(fresh)).toBe(revealed.skill);
  expect([stuck, guided]).not.toContain(fresh);
  await expect(aid).toHaveCount(0);
  await expect(kid.getByText("Now try one on your own.")).toBeVisible();
  await expect(kid.getByText("11 done · 1 left")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-recovery-fresh.png"), fullPage: true });
  return { guided, exercises: [revealed, assisted, await answer(kid)] };
}

export async function proveDailyLesson(page: Page, info: TestInfo) {
  const { kid } = await pairTablet(page);
  await kid.setViewportSize({ width: 820, height: 900 });
  await kid.emulateMedia({ reducedMotion: "reduce" });
  const weekday = await showDayOff(page, kid, info);
  const attempts: string[] = [];
  kid.on("request", (request) => {
    if (request.url().endsWith("/attempts")) attempts.push(request.url());
  });
  const start = kid.getByRole("button", { name: "Start main mission" });
  const chooser = sideChooser(kid);
  await expect(chooser.open).toBeEnabled();
  const saved = nextStart(kid, "main");
  await start.click();
  const response = await saved;
  expect(response.request().postDataJSON()).toEqual({ practice_date: expect.any(String) });
  const dailyMission = await response.json();
  expect(dailyMission).toMatchObject({
    mission_id: expect.any(String), source_receipt_id: null, status: "started", sequence: 1,
  });
  const task = kid.locator(".numeric-calculation");
  const first = await task.getAttribute("aria-label");
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  await expect(kid.getByText(/^\d+ · \d+ = \d+$/)).toHaveCount(1);
  await kid.getByRole("button", { name: "Show me an example" }).click();
  await expect(kid.getByText(/^\d+ · \d+ = \d+$/)).toHaveCount(3);
  expect(attempts).toHaveLength(0);
  await kid.screenshot({ path: info.outputPath("daily-guidance.png"), fullPage: true });
  await kid.getByRole("button", { name: "Take a break" }).click();
  await editRoutine(page, weekday, false, "15");
  await kid.reload();
  await expect(kid.getByText("Time left: about 10 min.")).toBeVisible();
  await expect(kid.getByText("Questions left: 12")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-routine-edit-resume.png") });
  await kid.getByRole("button", { name: "Continue main mission" }).click();
  await expect(task).toHaveAttribute("aria-label", first ?? "");
  await expect(kid.getByText(/^\d+ · \d+ = \d+$/)).toHaveCount(3);
  await expect(kid.getByRole("button", { name: "Show me an example" })).toHaveCount(0);
  const dailyExercises = [await answer(kid, true)];
  await answer(kid, false);
  dailyExercises.push(await answer(kid, true));
  const pending = await visibleTask(kid);
  await kid.getByRole("button", { name: "Take a break" }).click();
  await kid.reload();
  await expect(kid.getByText("Questions left: 10")).toBeVisible();
  await expect(kid.getByText("Time left: about 9 min.")).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-routine-partial-resume.png") });
  await kid.getByRole("button", { name: "Continue main mission" }).click();
  expect(await visibleTask(kid)).toBe(pending);
  const hint = kid.waitForResponse((response) => response.url().endsWith("/help"));
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  expect(await (await hint).json()).toMatchObject({ kind: "hint" });
  await expect(kid.getByRole("button", { name: "Show me an example" })).toBeVisible();
  const guided = new Set<string>();
  for (let step = 2; step < 9; step++) {
    const skill = visibleSkill(await visibleTask(kid));
    if ((skill === "addition" || skill === "subtraction" || skill === "tens") && !guided.has(skill)) {
      await proveMentalGuide(kid, skill, info);
      guided.add(skill);
    }
    dailyExercises.push(await answer(kid, true));
  }
  const recovery = await proveAutomaticRecovery(kid, info);
  dailyExercises.push(...recovery.exercises);
  expect([...guided].sort()).toEqual(["addition", "subtraction", "tens"]);
  expect([...new Set(dailyExercises.map(({ skill }) => skill))].sort())
    .toEqual(["addition", "comparison", "division", "hundreds", "multiplication", "subtraction", "tens", "thousands"]);
  const done = kid.getByText(/Done for today!/);
  await expect(done).toBeVisible();
  await expect(emberReadout(kid, 10, "en", "runner.reward")).toBeVisible();
  await expect(chooser.open).toHaveCount(0);
  await kid.getByRole("button", { name: "Deutsch" }).click();
  await expect(kid.getByRole("button", { name: "Für heute fertig" })).toBeVisible();
  await kid.screenshot({ path: info.outputPath("daily-complete.png") });
  await kid.getByRole("button", { name: "English" }).click();
  await kid.getByRole("button", { name: "Finish for today" }).click();
  await expect(chooser.open).toBeEnabled();
  await kid.reload();
  await expect(done).toBeVisible();
  await expect(start).toHaveCount(0);
  await expect(chooser.open).toBeEnabled();
  await kid.screenshot({ path: info.outputPath("daily-done.png") });
  const lastSideId = await proveExtraRound(kid, dailyExercises.map(({ fact }) => fact), info);
  await checkParentResult(page, recovery.guided, info);
  await kid.bringToFront();
  await chooser.open.click();
  const practiseAgain = kid.getByRole("radio", { name: "Practise again" });
  await expect(practiseAgain).toBeEnabled();
  await practiseAgain.check();
  await expect(sideEmberPreview(kid, 3)).toBeVisible();
  const next = nextStart(kid, "side");
  await chooser.start.click();
  const retryResponse = await next;
  expect(retryResponse.request().postDataJSON()).toEqual({
    practice_date: dailyMission.practice_date,
    latest_side_mission_id: lastSideId, selection: { mode: "retry", minutes: 5 },
  });
  expect(await retryResponse.json()).toMatchObject({ sequence: 3, source_receipt_id: null, status: "started" });
  await expect(task).toBeVisible();
}
