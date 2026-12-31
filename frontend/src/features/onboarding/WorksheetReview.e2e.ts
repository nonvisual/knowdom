import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import type { Page, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";
import { provePracticeFocus, proveTopicPause } from "./practiceFocusProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

test("a parent chooses a worksheet focus or confirms individual answers @F-002", async ({ page }, testInfo) => {
  test.setTimeout(120_000);
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox", { name: /I confirm/ }).check();
  await page.getByRole("button", { name: "Accept plan and create profile" }).click();
  await page.getByRole("button", { name: "Share a worksheet photo" }).click();
  const kid = await provePracticeFocus(page, testInfo);

  const reviewAnswers = page.getByRole("button", { name: "Review individual answers" });
  const choose = page.getByLabel("Take or choose a worksheet photo");
  const approve = page.getByRole("button", { name: "Approve and upload" });
  const attest = page.getByRole("checkbox", { name: /whole page is visible and legible/ });
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });

  const otherImage = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 100;
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await choose.setInputFiles({ name: "retake.png", mimeType: "image/png", buffer: Buffer.from(otherImage, "base64") });
  await attest.check();
  await approve.click();
  const failed = page.getByText("We couldn’t read the worksheet.", { exact: false });
  await expect(failed).toBeVisible({ timeout: 10_000 });
  const retry = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/retry"));
  await page.getByRole("button", { name: "Read photo again" }).click();
  expect((await retry).status()).toBe(202);
  await expect(failed).toBeVisible({ timeout: 10_000 });
  await expect(confirm).toHaveCount(0);
  await page.getByRole("button", { name: "Discard and take a new photo" }).click();

  const file = { name: "worksheet.png", mimeType: "image/png", buffer: await readFile(worksheet) };
  const upload = async () => {
    await choose.setInputFiles(file);
    await attest.check();
    const posted = page.waitForResponse((response) =>
      response.request().method() === "POST" && response.url().endsWith("/documents"));
    await approve.click();
    return posted;
  };
  const first = await upload();
  expect(first.status()).toBe(202);
  const original = await first.json();
  await reviewAnswers.click();
  await expect(confirm).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Discard and take a new photo" }).click();

  const retried = await upload();
  expect(retried.status()).toBe(202);
  expect(retried.request().postDataBuffer()).toEqual(first.request().postDataBuffer());
  expect(retried.request().headers()["idempotency-key"]).not.toBe(first.request().headers()["idempotency-key"]);
  const replacement = await retried.json();
  expect(replacement.document_id).not.toBe(original.document_id);
  expect(replacement.photo_id).not.toBe(original.photo_id);
  await reviewAnswers.click();
  await expect(confirm).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText("47 + 28 = 65")).toBeVisible();
  const exclude = page.getByLabel("Exclude from practice");
  await exclude.check();
  await expect(confirm).toHaveCount(0);
  await exclude.uncheck();
  await page.screenshot({ path: testInfo.outputPath("worksheet-review.png"), fullPage: true });
  await confirm.click();
  await expect(page.getByRole("status")).toHaveText("Worksheet confirmed.");
  await expect(page.locator("time")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("worksheet-receipt.png"), fullPage: true });
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await expect(page.getByRole("status")).toHaveText("Worksheet confirmed.");
  await page.getByRole("button", { name: "Previous confirmed worksheets" }).click();
  await page.getByRole("button", { name: /Worksheet 1 ·/ }).click();
  await expect(page.getByRole("listitem")).toContainText(" + ");
  await proveTopicPause(page, kid, testInfo);
  await checkMixedReview(page, testInfo);
});

async function checkMixedReview(page: Page, testInfo: TestInfo) {
  const documentId = randomUUID();
  const parentPath = `/api/v1/documents/${documentId}`;
  let issues = ["missing_item", "unsupported_layout"];
  let usable = [1, 3, 9];
  const rows = [
    { ordinal: 1, kind: "compare_natural", left: 8764, right: 8647,
      observed_sign: "<", sign_status: "visible", topic_id: "A9", observed_mark: "correct" },
    { ordinal: 2, kind: "excluded", reason: "unsupported_layout" },
    { ordinal: 3, operation: "addition", operands: [42, 36], observed_answer: "78",
      observed_mark: "uncertain", topic_id: "A2", legibility: "clear" },
    { ordinal: 4, kind: "compare_natural", left: 5000, right: 5000,
      observed_sign: null, sign_status: "blank", topic_id: "A9", observed_mark: "unmarked" },
    { ordinal: 5, kind: "neighbouring_multiples", target: 5000, step: 1000, observed_left: 4000,
      observed_right: null, topic_id: "A9", observed_mark: "unmarked" },
    { ordinal: 6, kind: "neighbouring_multiples", target: 10_000, step: 100, observed_left: 9900,
      observed_right: null, topic_id: null, observed_mark: "unmarked" },
    { ordinal: 7, kind: "neighbouring_multiples", target: 3500, step: null, observed_left: 3400,
      observed_right: 3600, topic_id: null, observed_mark: "unmarked" },
    { ordinal: 8, operation: "addition", blank_position: "result", operands: [34, 16], observed_answer: null,
      observed_mark: "unmarked", topic_id: "A2", legibility: "uncertain" },
    { ordinal: 9, operation: "addition", blank_position: "second_addend", operands: [34, 50], observed_answer: "17",
      observed_mark: "unmarked", topic_id: "A2", legibility: "clear" },
  ];
  await page.route("**/api/v1/kids/*/documents", (route) => route.fulfill({
    status: 202, json: { document_id: documentId, photo_id: randomUUID(), status: "extraction_queued" },
  }));
  await page.route(`**${parentPath}`, (route) => route.fulfill({ json: {
    document_id: documentId, status: "awaiting_review", photo_status: "awaiting_parent_review",
    elapsed_seconds: 4, estimated_seconds: 5, draft_revision: 1, receipt: null, topics: [],
    draft: {
      schema_version: "vision-extraction.v3", coverage: "incomplete",
      issues, items: rows,
    },
    coverage_allows_confirmation: true, usable, conflicts: usable.includes(1) ? [1] : [],
    arithmetic_checks: usable.includes(9) ? [{ ordinal: 9, expected_answer: 16, verdict: "incorrect" }] : [],
  } }));
  await page.route(`**${parentPath}/confirm`, (route) => {
    expect(route.request().postDataJSON()).toEqual({ draft_revision: 1, excluded: [3] });
    return route.fulfill({ json: {
      kid_id: randomUUID(), receipt_id: randomUUID(), next_practice_date: "2026-12-17",
      confirmed_items: [{
        draft: { kind: "compare_natural", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9",
          left: 8764, right: 8647 },
        answer: "<", observed_mark: "correct",
      }, {
        operation: "addition", blank_position: "second_addend", operands: [34, 50],
        answer: "17", observed_mark: "unmarked",
      }],
    } });
  });
  await page.route(`**${parentPath}/result`, (route) => route.fulfill({ json: { status: "pending" } }));
  await page.bringToFront();
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "mixed-fixture.png", mimeType: "image/png", buffer: await readFile(worksheet),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });
  const reviewAnswers = page.getByRole("button", { name: "Review individual answers" });
  await reviewAnswers.click();
  await expect(page.getByText("8.764 < 8.647")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Some work may be missing.");
  await expect(page.getByRole("button", { name: "Discard and take a new photo" })).toBeVisible();
  await expect(confirm).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("worksheet-coverage-advisory.png"), fullPage: true });

  usable = [];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await reviewAnswers.click();
  await expect(page.getByRole("alert")).toContainText("Some work may be missing.");
  await expect(confirm).toHaveCount(0);

  usable = [1, 3, 9];
  issues = ["uncertain_mark"];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await reviewAnswers.click();
  await expect(page.getByRole("alert")).toContainText("Some worksheet marks are unclear.");
  await expect(confirm).toBeVisible();

  issues = ["unsupported_layout"];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await reviewAnswers.click();
  await expect(page.getByRole("alert")).toContainText("Skipped tasks don’t count as mistakes");
  await expect(confirm).toBeVisible();
  const comparison = page.getByRole("listitem").filter({ hasText: "8.764 < 8.647" });
  await expect(comparison).toContainText("Marked correct on the worksheet.");
  await expect(comparison).toContainText("The mark disagrees with the math.");
  const skipped = page.getByRole("listitem").filter({ hasText: "Task not checked" });
  await expect(skipped).toContainText("Skipped: the task may be unsupported or unclear.");
  await expect(skipped.getByRole("checkbox")).toHaveCount(0);
  await expect(page.getByText("No comparison sign written")).toBeVisible();
  await expect(page.getByText("Neighbouring thousands: 4.000 · 5.000 · ?")).toBeVisible();
  await expect(page.getByText("This number is outside the task range.")).toBeVisible();
  await expect(page.getByText("Step size unclear: 3.400 · 3.500 · 3.600")).toBeVisible();
  await expect(page.getByText("The worksheet mark is unclear.")).toBeVisible();
  const resultBlank = page.getByText("34 + 16 = □", { exact: true });
  await expect(resultBlank).toBeVisible();
  const missingAddend = page.getByRole("listitem").filter({ hasText: "34 + □ = 50" });
  await expect(missingAddend).toContainText("Written answer: 17");
  await expect(missingAddend).toContainText("The answer is incorrect. Expected answer: 16");
  await expect(page.getByRole("checkbox", { name: "Exclude from practice" })).toHaveCount(3);
  await missingAddend.scrollIntoViewIfNeeded();
  await expect(resultBlank).toBeInViewport({ ratio: 1 });
  await expect(missingAddend).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: testInfo.outputPath("worksheet-mixed-review.png") });

  issues = ["missing_item", "unsupported_layout"];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await reviewAnswers.click();
  await expect(page.getByRole("alert")).toContainText("Some work may be missing.");
  await page.getByRole("listitem").filter({ hasText: "42 + 36 = 78" }).getByRole("checkbox").check();
  await confirm.click();
  await expect(page.getByRole("status")).toHaveText("Worksheet confirmed.");
}

test("a parent reopens a saved mixed worksheet and completed mixed session after reload @F-002", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_HISTORY_EMAIL: email, KNOWDOM_TEST_HISTORY_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing persisted synthetic history fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.reload();

  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "Previous confirmed worksheets" }).click();
  await page.getByRole("button", { name: /Worksheet 1 ·/ }).click();
  const comparison = page.getByRole("listitem").filter({ hasText: "8.764 < 8.647" });
  await expect(comparison).toContainText("Marked correct on the worksheet.");
  const arithmetic = page.getByRole("listitem").filter({ hasText: "8 + 7 = 15" });
  await expect(arithmetic).toContainText("The worksheet mark is unclear.");
  const receiptRows = page.getByRole("listitem");
  await expect(receiptRows.filter({ hasText: "34 + □ = 50" })).toContainText("34 + □ = 50 · Written answer: 17");
  await expect(receiptRows.filter({ hasText: "□ + 16 = 50" })).toContainText("□ + 16 = 50 · Written answer: 35");
  await page.screenshot({ path: testInfo.outputPath("worksheet-saved-mixed.png"), fullPage: true });

  await page.getByRole("button", { name: "Practice history", exact: true }).click();
  await page.getByRole("button", { name: /Complete.*12/ }).click();
  await expect(page.getByText("Comparing numbers", { exact: true })).toBeVisible();
  await expect(page.getByText("Addition", { exact: true })).toBeVisible();
  const revealed = page.getByRole("listitem").filter({ hasText: "Answer revealed" });
  await expect(revealed).toContainText(/\d\s+□\s+\d/);
  await expect(revealed).toContainText("Submitted: ? → ?");
  await expect(revealed).toContainText(/Correct answer: [<=>]/);
  const retried = page.getByRole("listitem").filter({ hasText: /Submitted: \d+ → \d+/ });
  for (const equation of [/^(\d+) \+ □ = (\d+)$/, /^□ \+ (\d+) = (\d+)$/]) {
    const addendAttempt = retried.filter({ has: page.getByText(equation) });
    const task = addendAttempt.getByText(equation);
    await expect(task).toBeVisible();
    const operands = (await task.innerText()).match(equation);
    if (!operands) throw new Error("Missing printed operands in the saved task");
    const solution = Number(operands[2]) - Number(operands[1]);
    await expect(addendAttempt.getByText(`Submitted: ${solution + 1} → ${solution}`, { exact: true })).toBeVisible();
    await expect(addendAttempt).toContainText(new RegExp(`Correct answer: ${solution}$`));
  }
  await page.getByText("Show first-try answers (9)", { exact: true }).click();
  const arithmeticAttempts = page.getByRole("listitem").filter({ hasText: /\d \+ \d/ });
  await expect(arithmeticAttempts.first()).toContainText(/Submitted: \d+/);
  await expect(arithmeticAttempts.first()).toContainText(/Correct answer: \d+/);
  await page.screenshot({ path: testInfo.outputPath("worksheet-saved-mixed-session.png"), fullPage: true });
  await arithmeticAttempts.first().scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath("worksheet-saved-mixed-session-arithmetic.png"), fullPage: true });
});

async function signInNeighbourParent(page: Page) {
  const { KNOWDOM_TEST_NEIGHBOUR_EMAIL: email, KNOWDOM_TEST_NEIGHBOUR_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing persisted neighbour history fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
}

test("a parent distinguishes worksheet gaps and keeps practice available @F-002", async ({ page }, testInfo) => {
  await signInNeighbourParent(page);
  const first = randomUUID();
  const replacement = randomUUID();
  const incompatible = randomUUID();
  const gapRows = [
    { kind: "compare_natural", left: 20_001, right: 20_002, observed_sign: "<",
      sign_status: "visible", topic_id: null, observed_mark: "unmarked" },
    { operation: "addition", operands: [21, 18], observed_answer: null,
      observed_mark: "unmarked", topic_id: "A2", legibility: "uncertain" },
    { kind: "excluded", reason: "unsupported_layout" },
    { kind: "compare_natural", left: 4200, right: 4300, observed_sign: null,
      sign_status: "blank", topic_id: "A9", observed_mark: "unmarked" },
    { kind: "neighbouring_multiples", target: 3467, step: null, observed_left: 3400,
      observed_right: 3500, topic_id: null, observed_mark: "unmarked" },
  ];
  const acceptedRows = Array.from({ length: 25 }, (_, index) => ({
    ordinal: index + 1, operation: "addition", operands: [20 + index, 21],
    observed_answer: String(41 + index), observed_mark: "unmarked", topic_id: "A2", legibility: "clear",
  }));
  const draft = (mixed: boolean) => ({
    schema_version: "vision-extraction.v3", coverage: "incomplete",
    issues: mixed ? ["missing_item", "unsupported_layout", "illegible_item"] : ["unsupported_layout"],
    items: [...(mixed ? acceptedRows : []), ...gapRows.map((row, index) =>
      ({ ...row, ordinal: (mixed ? acceptedRows.length : 0) + index + 1 }))],
  });
  let uploads = 0;
  let retried = false;
  await page.route("**/api/v1/kids/*/documents", (route) => route.fulfill({
    status: 202, json: { document_id: [incompatible, first, replacement][uploads++], photo_id: randomUUID(), status: "extraction_queued" },
  }));
  await page.route(`**/api/v1/documents/${incompatible}`, (route) => route.fulfill({ json: {
    document_id: incompatible, status: "awaiting_review", photo_status: "awaiting_parent_review",
    elapsed_seconds: 4, estimated_seconds: 5, draft_revision: null, receipt: null,
    topics: [], draft: null, coverage_allows_confirmation: false, usable: [], conflicts: [],
  } }));
  await page.route(`**/api/v1/documents/${incompatible}/discard`, (route) => route.fulfill({ status: 204 }));
  await page.route(`**/api/v1/documents/${first}/retry`, (route) => {
    retried = true;
    return route.fulfill({ status: 202, json: { status: "extraction_queued" } });
  });
  await page.route(`**/api/v1/documents/${first}/discard`, (route) => route.fulfill({ status: 204 }));
  for (const id of [first, replacement]) {
    const mixed = id === replacement;
    await page.route(`**/api/v1/documents/${id}`, (route) => {
      const ready = mixed || retried;
      return route.fulfill({ json: {
        document_id: id, status: ready ? "awaiting_review" : "pending",
        photo_status: ready ? "awaiting_parent_review" : "extraction_failed",
        elapsed_seconds: 4, estimated_seconds: 5, draft_revision: ready ? 1 : null, receipt: null,
        topics: mixed ? ["addition"] : [], draft: ready ? draft(mixed) : null,
        coverage_allows_confirmation: ready, usable: mixed ? acceptedRows.map((row) => row.ordinal) : [],
        conflicts: [],
      } });
    });
  }
  const receipt = {
    kid_id: randomUUID(), receipt_id: randomUUID(), next_practice_date: "2026-12-29",
    confirmed_items: acceptedRows.map((row) => ({
      ordinal: row.ordinal, operation: row.operation, operands: row.operands,
      answer: row.observed_answer, observed_mark: row.observed_mark,
    })),
  };
  const confirmationKeys: string[] = [];
  await page.route(`**/api/v1/documents/${replacement}/confirm`, (route) => {
    expect(route.request().postDataJSON()).toEqual({ draft_revision: 1, excluded: [] });
    confirmationKeys.push(route.request().headers()["idempotency-key"]);
    // Simulate a committed confirmation whose first response is unreadable.
    return route.fulfill({ json: confirmationKeys.length === 1 ? {} : receipt });
  });
  await page.route(`**/api/v1/documents/${replacement}/result`, (route) => route.fulfill({ json: { status: "pending" } }));

  await page.getByRole("button", { name: "Worksheets" }).click();
  async function upload(mixed: boolean, incompatibleDraft = false) {
    const printed = [
      ...(mixed ? acceptedRows.map((row) => `${row.operands.join(" + ")} = ${row.observed_answer}`) : []),
      "20.001 < 20.002", "21 + 18 = ____", "T | H | Z | E", "4.200 ____ 4.300", "3.400  ·  3.467  ·  3.500",
    ];
    const photo = await page.evaluate((tasks) => {
      const canvas = document.createElement("canvas");
      canvas.width = 680;
      canvas.height = 960;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Cannot draw the synthetic worksheet");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#000";
      ctx.font = "22px monospace";
      tasks.forEach((task, index) => ctx.fillText(task, Math.floor(index / 15) * 320 + 32, (index % 15) * 52 + 45));
      ctx.fillText("71 + 2 = ____", 32, 969); // A clipped task is not one of the five detected skips.
      return canvas.toDataURL("image/png").split(",")[1];
    }, printed);
    const buffer = Buffer.from(photo, "base64");
    const name = incompatibleDraft ? "unreadable-draft.png" : mixed ? "mixed-25-plus-5.png" : "no-usable-rows.png";
    await testInfo.attach(name, { body: buffer, contentType: "image/png" });
    await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
      name, mimeType: "image/png", buffer,
    });
    await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
    await page.getByRole("button", { name: "Approve and upload" }).click();
  }
  const review = page.getByRole("button", { name: "Review individual answers" });
  const retake = page.getByRole("button", { name: "Discard and take a new photo" });
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });
  await upload(false, true);
  await expect(page.getByRole("alert")).toContainText("Knowdom can’t open the detected tasks.");
  await expect(confirm).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Read photo again" })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("worksheet-incompatible.png") });
  await retake.click();
  await upload(false);
  await page.getByRole("button", { name: "Read photo again" }).click();
  await expect(page.getByText("We couldn’t use any answers from this photo.", { exact: false })).toBeVisible();
  await expect(page.getByText(/Nothing counts as a mistake/)).toBeVisible();
  await expect(page.getByText(/whole page taken from above/)).toBeVisible();
  await expect(page.getByText(/Compare the detected tasks|Skipped tasks don’t count|No supported practice topics/)).toHaveCount(0);
  const defaultSaved = page.waitForResponse((response) =>
    response.request().method() === "PUT" && response.url().endsWith("/practice-focus"));
  await page.getByRole("button", { name: "Let Knowdom choose" }).click();
  expect((await defaultSaved).status()).toBe(200);
  await expect(retake).toBeEnabled();
  await review.click();
  await expect(confirm).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("worksheet-no-usable-rows.png"), fullPage: true });

  await retake.click();
  await upload(true);
  await expect(page.getByText("The reader can’t tell how many tasks are missing.", { exact: false })).toBeVisible();
  await review.click();
  const rows = page.locator(".worksheet-rows li");
  await expect(rows).toHaveCount(30);
  await expect(rows.getByRole("checkbox", { name: "Exclude from practice" })).toHaveCount(25);
  await expect(rows.nth(25)).toContainText("Skipped: this task is not supported.");
  await expect(rows.nth(26)).toContainText("Skipped: the answer is missing or unreadable.");
  await expect(rows.nth(27)).toContainText("Skipped: the task may be unsupported or unclear.");
  await expect(rows.nth(28)).toContainText("No comparison sign written");
  await expect(rows.nth(29)).toContainText("Step size unclear");
  await expect(page.getByRole("alert")).toContainText("Skipped tasks don’t count as mistakes");
  await rows.nth(25).scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath("worksheet-five-skips.png") });

  await confirm.click();
  await expect(page.getByRole("button", { name: "Check for draft" })).toBeVisible();
  await confirm.click();
  await expect(page.getByText("Worksheet confirmed.", { exact: true })).toBeVisible();
  expect(confirmationKeys).toEqual([expect.any(String), confirmationKeys[0]]);
  await page.screenshot({ path: testInfo.outputPath("worksheet-gap-confirmed.png"), fullPage: true });
});

test("a parent reopens an out-of-range submission and its siblings in saved mixed results @F-002", async ({
  page,
}, testInfo) => {
  await signInNeighbourParent(page);
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "Previous confirmed worksheets" }).click();
  await page.getByRole("button", { name: /Worksheet 1 ·/ }).click();
  await expect(page.getByText("Neighbouring hundreds of 3.467: 3.500 · 3.400")).toBeVisible();
  await expect(page.getByText("Neighbouring thousands of 3.467: 3.000 · 4.000")).toBeVisible();
  await expect(page.getByText("8 + 7 = 15")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("worksheet-neighbours-saved.png"), fullPage: true });
  await page.getByRole("button", { name: "Practice history", exact: true }).click();
  await page.getByRole("button", { name: /Complete.*12/ }).click();
  await expect(page.getByText("Neighbouring hundreds", { exact: true })).toBeVisible();
  await expect(page.getByText("Neighbouring thousands", { exact: true })).toBeVisible();
  const revealed = page.getByRole("listitem").filter({ hasText: "Answer revealed" });
  await expect(revealed).toContainText(/Submitted: [\d.]+ · 10\.001 → /);
  await expect(revealed).toContainText(/Correct answer: (?:\d{1,3}|[1-9]\.\d{3}|10\.000) · (?:\d{1,3}|[1-9]\.\d{3}|10\.000)$/);
  await page.screenshot({ path: testInfo.outputPath("worksheet-neighbours-result.png"), fullPage: true });
  await page.getByText("Show first-try answers (11)", { exact: true }).click();
  await expect(page.getByRole("listitem").filter({ hasText: /\d \+ \d/ }).first())
    .toContainText(/Correct answer: \d+/);
});

test("a parent excludes a swapped neighbour pair from a real pending mixed review @F-002", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_NEIGHBOUR_KID: kid, KNOWDOM_TEST_NEIGHBOUR_PENDING: document } = process.env;
  if (!kid || !document) throw new Error("Missing persisted pending review fixture");
  await signInNeighbourParent(page);
  await page.evaluate(({ kid, document }) => {
    sessionStorage.setItem(`knowdom.worksheet.${kid}`, document);
  }, { kid, document });
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "Review individual answers" }).click();
  const swapped = page.getByRole("listitem").filter({ hasText: "Neighbouring hundreds: 3.500 · 3.467 · 3.400" });
  const remaining = page.getByRole("listitem").filter({ hasText: "Neighbouring thousands: 3.000 · 3.467 · 4.000" });
  const incomplete = page.getByRole("listitem").filter({ hasText: "Neighbouring thousands: 4.000 · 5.000 · ?" });
  const unclear = page.getByRole("listitem").filter({ hasText: "Step size unclear: 3.400 · 3.500 · 3.600" });
  await expect(incomplete).toContainText("At least one answer is missing or unreadable.");
  await expect(unclear).toContainText("Skipped for practice.");
  await expect(incomplete.getByRole("checkbox")).toHaveCount(0);
  await expect(unclear.getByRole("checkbox")).toHaveCount(0);
  const excluded = swapped.getByRole("checkbox", { name: "Exclude from practice" });
  await excluded.check();
  await expect(excluded).toBeChecked();
  await expect(remaining.getByRole("checkbox")).not.toBeChecked();
  await page.screenshot({ path: testInfo.outputPath("worksheet-neighbours-pending.png"), fullPage: true });

  const confirmed = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith(`/documents/${document}/confirm`));
  await page.getByRole("button", { name: "Confirm worksheet" }).click();
  const response = await confirmed;
  expect(response.status()).toBe(200);
  expect(response.request().postDataJSON()).toEqual({ draft_revision: 1, excluded: [1] });
  expect(await response.json()).toMatchObject({
    confirmed_items: [
      { ordinal: 3, draft: { step: 1000 }, answer: "3000|4000" },
      { ordinal: 6, draft: { kind: "compare_natural" }, answer: "<" },
      { ordinal: 7, operation: "addition", answer: "15" },
    ],
  });
  await expect(page.getByText("Worksheet confirmed.", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "Previous confirmed worksheets" }).click();
  await page.getByRole("button", { name: /Worksheet 2 ·/ }).click();
  await expect(page.getByText("Neighbouring thousands of 3.467: 3.000 · 4.000")).toBeVisible();
  await expect(page.getByText("8.764 < 8.647")).toBeVisible();
  await expect(page.getByText("8 + 7 = 15")).toBeVisible();
  await expect(page.getByText("Neighbouring hundreds of 3.467: 3.500 · 3.400")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("worksheet-neighbours-excluded-receipt.png"), fullPage: true });
});
