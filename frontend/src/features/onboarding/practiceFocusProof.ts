import { readFile } from "node:fs/promises";
import type { Page, Route, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";
import { pairTablet } from "../../shared/pairTabletProof";

const mixedPage = new URL("../../../../docs/fixtures/lesson-focus.png", import.meta.url);
const focusRoute = "**/api/v1/kids/*/practice-focus";

async function upload(page: Page) {
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "lesson-focus.png", mimeType: "image/png", buffer: await readFile(mixedPage),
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
  let division = 0;
  for (let step = 0; step < 12; step++) {
    const calculation = kid.locator(".numeric-calculation");
    await expect(calculation).toBeVisible();
    const parts = (await calculation.getAttribute("aria-label"))?.match(/^(\d+) ([·:]) (\d+)$/);
    if (!parts) throw new Error("Expected an arithmetic question");
    const [, left, sign, right] = parts;
    if (sign === ":") division++;
    const answer = sign === "·" ? Number(left) * Number(right) : Number(left) / Number(right);
    await kid.getByLabel("Your answer", { exact: true }).fill(String(answer));
    await kid.getByRole("button", { name: "Check answer" }).click();
    await expect(kid.getByText(/Correct!/)).toBeVisible();
    await kid.getByRole("button", { name: "Continue", exact: true }).click();
  }
  return division;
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
  await kid.getByRole("button", { name: "Start today’s practice" }).click();
  const task = kid.locator(".numeric-calculation");
  await expect(task).toBeVisible();
  const first = await task.getAttribute("aria-label");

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
  await kid.getByRole("button", { name: "Continue practice" }).click();
  await expect(task).toHaveAttribute("aria-label", first ?? "");
  expect(await finishLesson(kid)).toBe(8);

  await page.bringToFront();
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
}
