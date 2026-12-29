import { readFile } from "node:fs/promises";
import type { Page, Route, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { pairTablet } from "../../shared/pairTabletProof";
import { emberReadout, launchSide, sideChooser } from "../../shared/practiceSlotsProof";
import { proofMessage } from "../../shared/localeProof";
import { answer, proveNumberSkills, visibleSkill, visibleTask } from "./curriculumProof";

const mixedPage = new URL("../../../../docs/fixtures/lesson-focus.png", import.meta.url);
const focusRoute = "**/api/v1/kids/*/practice-focus";

async function upload(page: Page, file = mixedPage) {
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "lesson-focus.png", mimeType: "image/png", buffer: await readFile(file),
  });
  await expect(page.getByRole("img", { name: "Worksheet photo to approve" })).toBeVisible();
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  const uploaded = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/documents"));
  await page.getByRole("button", { name: "Approve and upload" }).click();
  const response = await uploaded;
  expect(response.status()).toBe(202);
  return (await response.json()).document_id;
}

function nextFocusWrite(page: Page) {
  return page.waitForResponse((response) =>
    response.request().method() === "PUT" && response.url().endsWith("/practice-focus"));
}

async function finishLesson(kid: Page) {
  const count = kid.getByRole("progressbar");
  const total = Number(await count.getAttribute("max"));
  const done = Number(await count.getAttribute("value"));
  let division = 0;
  for (let step = done; step < total; step++) {
    if ((await answer(kid)).skill === "division") division++;
  }
  return division;
}

async function proveMentalFocus(page: Page, kid: Page, info: TestInfo) {
  const document = await upload(page, new URL("../../../../docs/fixtures/mental-arithmetic-focus.png", import.meta.url));
  const topics = page.getByRole("group", { name: "Topics detected on this page" });
  await expect(topics.getByRole("checkbox")).toHaveCount(2);
  await expect(topics.getByRole("checkbox", { name: "Addition" })).toBeChecked();
  await expect(topics.getByRole("checkbox", { name: "Subtraction" })).toBeChecked();
  await page.screenshot({ path: info.outputPath("worksheet-mental-focus.png"), fullPage: true });
  const saved = nextFocusWrite(page);
  await page.getByRole("button", { name: "Practise these topics" }).click();
  const selected = await saved;
  expect(selected.request().postDataJSON()).toEqual({
    document_id: document, draft_revision: 1, topics: ["addition", "subtraction"],
  });
  expect(await selected.json()).toEqual({ topics: ["addition", "subtraction"] });
  await expect(page.getByText(/Worksheet focus: Addition and Subtraction/)).toBeVisible();
  await kid.bringToFront();
  await launchSide(kid, "mix", "en", 10);
  const skills = [];
  for (let i = 0; i < 12; i++) skills.push((await answer(kid)).skill);
  expect(skills.filter((skill) => skill === "addition")).toHaveLength(4);
  expect(skills.filter((skill) => skill === "subtraction")).toHaveLength(4);
  await kid.getByRole("button", { name: "Finish for today" }).click();
  await page.bringToFront();
}

export async function provePracticeFocus(page: Page, info: TestInfo) {
  const chooseDefault = page.getByRole("button", { name: "Let Knowdom choose" });
  const useTopics = page.getByRole("button", { name: "Practise these topics" });
  const documentId = await upload(page);
  const { kid } = await pairTablet(page);
  await page.bringToFront();
  await page.getByRole("button", { name: "Worksheets" }).click();

  const topics = page.getByRole("group", { name: "Topics detected on this page" });
  await expect(topics.getByRole("checkbox", { name: "Division" })).toBeChecked();
  await expect(topics.getByRole("checkbox", { name: "Multiplication" })).toBeChecked();
  await expect(page.getByRole("button", { name: "Review individual answers" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm worksheet" })).toHaveCount(0);
  await topics.getByRole("checkbox", { name: "Multiplication" }).uncheck();
  await topics.getByRole("checkbox", { name: "Division" }).uncheck();
  await expect(useTopics).toBeDisabled();
  await topics.getByRole("checkbox", { name: "Division" }).check();
  await topics.screenshot({ path: info.outputPath("division-focus-selection.png") });

  // The actual server commits; the first success response is lost to the browser.
  const loseSave = async (route: Route) => {
    if (route.request().method() !== "PUT") return route.continue();
    const committed = await route.fetch();
    expect(committed.status()).toBe(200);
    await route.fulfill({ response: committed, json: null });
  };
  await page.route(focusRoute, loseSave);
  await useTopics.click();
  await expect(page.getByRole("alert")).toContainText("We couldn’t update the practice focus.");
  await page.unroute(focusRoute, loseSave);
  const saved = nextFocusWrite(page);
  await useTopics.click();
  const response = await saved;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON()).toEqual({ document_id: documentId, draft_revision: 1, topics: ["division"] });
  expect(await response.json()).toEqual({ topics: ["division"] });
  const selected = page.getByText(/Worksheet focus: Division\./);
  await expect(selected).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await expect(selected).toBeVisible();
  await page.getByRole("button", { name: "Previous confirmed worksheets" }).click();
  await expect(page.getByText("No worksheets confirmed yet.")).toBeVisible();

  await kid.bringToFront();
  await kid.getByRole("button", { name: "Start main mission" }).click();
  const task = kid.locator(".numeric-calculation");
  await expect(task).toBeVisible();
  const first = await visibleTask(kid);

  await page.bringToFront();
  const cleared = nextFocusWrite(page);
  await chooseDefault.click();
  const clearResponse = await cleared;
  expect(clearResponse.request().postDataJSON()).toEqual({});
  expect(await clearResponse.json()).toEqual({ topics: [] });
  await expect(page.getByText("Knowdom is choosing from Grade 4 topics.")).toBeVisible();
  await kid.bringToFront();
  await kid.getByRole("button", { name: "Take a break" }).click();
  await kid.reload();
  await kid.getByRole("button", { name: "Continue main mission" }).click();
  expect(await visibleTask(kid)).toBe(first);
  expect(await finishLesson(kid)).toBe(8);
  await expect(emberReadout(kid, 12, "en", "runner.reward")).toBeVisible();
  await kid.getByRole("button", { name: "Finish for today" }).click();

  await page.bringToFront();
  await upload(page, new URL("../../../../docs/fixtures/curriculum-numbers.png", import.meta.url));
  await expect(topics.getByRole("checkbox")).toHaveCount(3);
  await page.getByRole("button", { name: "Review individual answers" }).click();
  await expect(page.locator(".worksheet-rows li").first()).toContainText("Skipped: the task may be unsupported or unclear.");
  await page.getByRole("button", { name: "Back to detected topics" }).click();
  await topics.screenshot({ path: info.outputPath("worksheet-number-skills.png") });
  const numbers = nextFocusWrite(page);
  await useTopics.click();
  expect((await (await numbers).json()).topics.sort()).toEqual(["comparison", "hundreds", "thousands"]);
  await expect(page.getByText("No worksheets confirmed yet.")).toBeVisible();
  await proveNumberSkills(kid, info);
  await kid.getByRole("button", { name: "Finish for today" }).click();

  await page.bringToFront();
  await proveMentalFocus(page, kid, info);
  await upload(page);
  const both = nextFocusWrite(page);
  await useTopics.click();
  expect((await both).request().postDataJSON().topics).toEqual(["multiplication", "division"]);
  await expect(page.getByText(/Worksheet focus: Multiplication and Division\./)).toBeVisible();
  await page.getByRole("button", { name: "Dashboard" }).click();
  const result = page.getByRole("region", { name: "Last completed daily lesson" });
  await expect(result.getByRole("definition")).toHaveText(["12", "0", "0"]);
  await result.screenshot({ path: info.outputPath("focus-preserves-parent-result.png") });
  await page.getByRole("button", { name: "Worksheets" }).click();
  return kid;
}

const deferRoute = "**/kid/missions/*/exercises/*/defer";

function nextDeferral(kid: Page) {
  return kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/defer"));
}

export async function proveTopicPause(page: Page, kid: Page, info: TestInfo) {
  const chooser = sideChooser(kid);
  const task = kid.locator(".numeric-calculation");
  const count = kid.getByRole("progressbar");
  const defer = kid.getByRole("button", { name: "We haven’t learned this yet" });
  await kid.bringToFront();
  await launchSide(kid, "mix", "en", 10);
  expect((await answer(kid)).skill).toBe("multiplication");
  await expect(task).toHaveAttribute("aria-label", / : /);
  const division = await task.getAttribute("aria-label");
  const total = await count.getAttribute("max");
  await kid.getByRole("button", { name: "Give me a hint" }).click();
  await expect(kid.getByText("Start with this fact.")).toBeVisible();
  await defer.screenshot({ path: info.outputPath("topic-pause-action.png") });

  // The actual server commits. Only this browser's first response is made unusable.
  let committed: unknown;
  await kid.route(deferRoute, async (route) => {
    const response = await route.fetch();
    committed = await response.json();
    await route.fulfill({ response, json: null });
  }, { times: 1 });
  const first = nextDeferral(kid);
  await defer.click();
  const sent = await first;
  expect(sent.status()).toBe(200);
  expect(sent.request().postData()).toBeNull();
  expect(committed).toMatchObject({
    status: "started", prompt: { phase: 1, assistance: null, parameters: expect.any(Object) }, reward: null,
  });
  await expect(kid.getByRole("alert")).toBeVisible();
  const retry = nextDeferral(kid);
  await kid.getByRole("button", { name: "Send again" }).click();
  const replay = await retry;
  expect(replay.status()).toBe(200);
  expect(replay.url()).toBe(sent.url());
  const key = sent.request().headers()["idempotency-key"];
  expect(key).toMatch(/^[a-f\d-]{36}$/);
  expect(replay.request().headers()["idempotency-key"]).toBe(key);
  expect(await replay.json()).toEqual(committed);
  await expect(kid.getByText("We’ll save this topic for later. This doesn’t count as a mistake.")).toBeVisible();
  await expect(kid.getByText("Start with this fact.")).toHaveCount(0);
  await expect(count).toHaveAttribute("max", total ?? "");
  await expect(count).toHaveAttribute("value", "1");
  const replacement = await visibleTask(kid);
  expect(replacement).not.toContain(" : ");
  expect(replacement).not.toBe(division);
  await kid.screenshot({ path: info.outputPath("topic-pause-replaced.png") });
  await kid.reload();
  await chooser.resume.click();
  expect(await visibleTask(kid)).toBe(replacement);
  await expect(count).toHaveAttribute("value", "1");
  expect(await finishLesson(kid)).toBe(0);

  await page.bringToFront();
  await page.getByRole("button", { name: "Practice history", exact: true }).click();
  const changed = page.getByRole("button", { name: new RegExp(`${total} of ${total} exercises completed`) }).first();
  await changed.click();
  const saved = changed.locator("..");
  await expect(saved.getByRole("definition")).toHaveText([total ?? "", "0", "0"]);
  await expect(saved.getByText("Division", { exact: true })).toHaveCount(0);
  await saved.screenshot({ path: info.outputPath("topic-pause-parent-result.png") });

  // An unfocused round includes all remaining skills; pausing only the
  // skills in a focused snapshot need not exhaust the curriculum.
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "Let Knowdom choose" }).click();
  await expect(page.getByText("Knowdom is choosing from Grade 4 topics.")).toBeVisible();
  await kid.bringToFront();
  await kid.getByRole("button", { name: "Finish for today" }).click();
  const balance = await kid.getByText(new RegExp(`^${proofMessage("en", "practice.balance")} `)).textContent();
  const started = kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/kid/missions/side"));
  await launchSide(kid, "mix", "en", 10);
  expect((await (await started).json()).blocks.map((block: { topic_id: string }) => block.topic_id).sort())
    .toEqual(["A2", "A9"]);
  const remaining = new Set(["multiplication", "comparison", "hundreds", "thousands", "addition", "subtraction", "tens"]);
  while (remaining.size > 1) {
    const text = await visibleTask(kid);
    const skill = visibleSkill(text);
    expect(remaining.delete(skill)).toBe(true);
    const change = nextDeferral(kid);
    await defer.click();
    expect(await (await change).json()).toMatchObject({ status: "started", prompt: { remaining: 12 } });
    await expect.poll(() => visibleTask(kid)).not.toBe(text);
  }
  await kid.getByRole("button", { name: "Deutsch" }).click();
  const stopped = nextDeferral(kid);
  await kid.getByRole("button", { name: "Das hatten wir noch nicht" }).click();
  expect(await (await stopped).json()).toEqual({ status: "expired", prompt: null, reward: null });
  await expect(kid.getByRole("status").filter({ hasText: "Für diese Runde gibt es keine anderen Aufgaben." })).toBeVisible();
  const germanChooser = sideChooser(kid, "de");
  await germanChooser.open.click();
  await expect(germanChooser.fresh).toBeEnabled();
  await expect(germanChooser.mix).toHaveCount(0);
  await kid.screenshot({ path: info.outputPath("topic-pause-no-alternative-de.png") });
  await kid.getByRole("button", { name: "English" }).click();
  await chooser.back.click();
  await expect(kid.getByText(balance ?? "", { exact: true })).toBeVisible();
  await expect(kid.getByRole("button", { name: "Start main mission" })).toHaveCount(0);
  await chooser.open.click();
  await expect(chooser.mix).toHaveCount(0);
  await expect(chooser.fresh).toBeEnabled();
  await kid.reload();
  await expect(kid.getByText(/^Done for today!/)).toBeVisible();
  await chooser.open.click();
  await expect(chooser.mix).toHaveCount(0);
  await expect(chooser.fresh).toBeEnabled();
  await kid.screenshot({ path: info.outputPath("topic-pause-no-alternative-reloaded.png") });

  await page.bringToFront();
  await page.getByRole("button", { name: "Upload another worksheet" }).click();
  await upload(page);
  const topics = page.getByRole("group", { name: "Topics detected on this page" });
  await topics.getByRole("checkbox", { name: "Multiplication" }).uncheck();
  const confirmed = nextFocusWrite(page);
  await page.getByRole("button", { name: "Practise these topics" }).click();
  expect(await (await confirmed).json()).toEqual({ topics: ["division"] });
  await kid.bringToFront();
  await chooser.back.click();
  await kid.getByRole("button", { name: "Check for practice" }).click();
  await launchSide(kid, "mix", "en", 10);
  await expect(task).toHaveAttribute("aria-label", / : /);
  await kid.screenshot({ path: info.outputPath("topic-pause-confirmed-division-returns.png") });
}
