import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import type { Page, TestInfo } from "@playwright/test";

import { expect, test } from "../../shared/browserProof";

const worksheet = new URL("../../../../docs/fixtures/m1-a4-single-error/worksheet.png", import.meta.url);

test("a parent confirms a reviewed worksheet and sees the committed receipt @F-002", async ({ page }, testInfo) => {
  const { KNOWDOM_TEST_PARENT_EMAIL: email, KNOWDOM_TEST_PARENT_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing synthetic parent fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("radio", { name: "Cloudwood" }).check();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await page.getByRole("button", { name: "Worksheets" }).click();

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
  await expect(page.getByText("This draft is no longer available.", { exact: false })).toBeVisible({ timeout: 10_000 });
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
  await expect(confirm).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Discard and take a new photo" }).click();

  const retried = await upload();
  expect(retried.status()).toBe(202);
  expect(retried.request().postDataBuffer()).toEqual(first.request().postDataBuffer());
  expect(retried.request().headers()["idempotency-key"]).not.toBe(first.request().headers()["idempotency-key"]);
  const replacement = await retried.json();
  expect(replacement.document_id).not.toBe(original.document_id);
  expect(replacement.photo_id).not.toBe(original.photo_id);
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
  await checkMixedReview(page, testInfo);
});

async function checkMixedReview(page: Page, testInfo: TestInfo) {
  const documentId = randomUUID();
  const parentPath = `/api/v1/documents/${documentId}`;
  let issues = ["missing_item", "unsupported_layout"];
  let usable = [1, 3];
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
  ];
  await page.route("**/api/v1/kids/*/documents", (route) => route.fulfill({
    status: 202, json: { document_id: documentId, photo_id: randomUUID(), status: "extraction_queued" },
  }));
  await page.route(`**${parentPath}`, (route) => route.fulfill({ json: {
    document_id: documentId, status: "awaiting_review", photo_status: "awaiting_parent_review",
    elapsed_seconds: 4, estimated_seconds: 5, draft_revision: 1, receipt: null,
    draft: {
      schema_version: "vision-extraction.v3", coverage: "incomplete",
      issues, items: rows,
    },
    coverage_allows_confirmation: true, usable, conflicts: usable.includes(1) ? [1] : [],
  } }));
  await page.route(`**${parentPath}/confirm`, (route) => {
    expect(route.request().postDataJSON()).toEqual({ draft_revision: 1, excluded: [3] });
    return route.fulfill({ json: {
      kid_id: randomUUID(), receipt_id: randomUUID(), next_practice_date: "2026-12-17",
      confirmed_items: [{
        draft: { kind: "compare_natural", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9",
          left: 8764, right: 8647 },
        answer: "<", observed_mark: "correct",
      }],
    } });
  });
  await page.route(`**${parentPath}/result`, (route) => route.fulfill({ json: { status: "pending" } }));
  await page.getByRole("button", { name: "Upload another worksheet" }).click();
  await page.getByLabel("Take or choose a worksheet photo").setInputFiles({
    name: "mixed-fixture.png", mimeType: "image/png", buffer: await readFile(worksheet),
  });
  await page.getByRole("checkbox", { name: /whole page is visible and legible/ }).check();
  await page.getByRole("button", { name: "Approve and upload" }).click();
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });
  await expect(page.getByText("8.764 < 8.647")).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Some work may be missing.");
  await expect(page.getByRole("button", { name: "Discard and take a new photo" })).toBeVisible();
  await expect(confirm).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("worksheet-coverage-advisory.png"), fullPage: true });

  usable = [];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await expect(page.getByRole("alert")).toContainText("Some work may be missing.");
  await expect(confirm).toHaveCount(0);

  usable = [1, 3];
  issues = ["uncertain_mark"];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await expect(page.getByRole("alert")).toContainText("Some worksheet marks are unclear.");
  await expect(confirm).toBeVisible();

  issues = ["unsupported_layout"];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await expect(page.getByRole("alert")).toContainText("are skipped and won’t be used for practice");
  await expect(confirm).toBeVisible();
  const comparison = page.getByRole("listitem").filter({ hasText: "8.764 < 8.647" });
  await expect(comparison).toContainText("Marked correct on the worksheet.");
  await expect(comparison).toContainText("The mark disagrees with the math.");
  await expect(page.getByText("Unsupported task")).toBeVisible();
  await expect(page.getByText("No comparison sign written")).toBeVisible();
  await expect(page.getByText("Neighbouring thousands: 4.000 · 5.000 · ?")).toBeVisible();
  await expect(page.getByText("This number is outside the task range.")).toBeVisible();
  await expect(page.getByText("Step size unclear: 3.400 · 3.500 · 3.600")).toBeVisible();
  await expect(page.getByText("The worksheet mark is unclear.")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "Exclude from practice" })).toHaveCount(2);
  await page.screenshot({ path: testInfo.outputPath("worksheet-mixed-review.png"), fullPage: true });

  issues = ["missing_item", "unsupported_layout"];
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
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
  await page.screenshot({ path: testInfo.outputPath("worksheet-saved-mixed.png"), fullPage: true });

  await page.getByRole("button", { name: "Practice history", exact: true }).click();
  await page.getByRole("button", { name: /Complete.*12/ }).click();
  await expect(page.getByText("Comparing numbers", { exact: true })).toBeVisible();
  await expect(page.getByText("Addition", { exact: true })).toBeVisible();
  const revealed = page.getByRole("listitem").filter({ hasText: "Answer revealed" });
  await expect(revealed).toContainText(/\d\s+□\s+\d/);
  await expect(revealed).toContainText("Submitted: ? → ?");
  await expect(revealed).toContainText(/Correct answer: [<=>]/);
  await page.getByText("Show first-try answers (11)", { exact: true }).click();
  const arithmeticAttempts = page.getByRole("listitem").filter({ hasText: /\d \+ \d/ });
  await expect(arithmeticAttempts.first()).toContainText(/Submitted: \d+/);
  await expect(arithmeticAttempts.first()).toContainText(/Correct answer: \d+/);
  await page.screenshot({ path: testInfo.outputPath("worksheet-saved-mixed-session.png"), fullPage: true });
  await arithmeticAttempts.first().scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath("worksheet-saved-mixed-session-arithmetic.png"), fullPage: true });
});

test("a parent reopens observed neighbour pairs and sees both steps in saved results @F-002", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_NEIGHBOUR_EMAIL: email, KNOWDOM_TEST_NEIGHBOUR_PASSWORD: password } = process.env;
  if (!email || !password) throw new Error("Missing persisted neighbour history fixture");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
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
  await expect(page.getByRole("listitem").filter({ hasText: "Answer revealed" }))
    .toContainText(/Correct answer: [\d.]+ · [\d.]+/);
  await page.screenshot({ path: testInfo.outputPath("worksheet-neighbours-result.png"), fullPage: true });
});
