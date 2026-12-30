import { randomUUID } from "node:crypto";

import { expect, test } from "../../shared/browserProof";

test("a parent reviews the explicit split and sees one linked outcome (simulated responses) @F-002", async ({
  page,
}, testInfo) => {
  const { KNOWDOM_TEST_NEIGHBOUR_KID: kid, KNOWDOM_TEST_NEIGHBOUR_EMAIL: email,
    KNOWDOM_TEST_NEIGHBOUR_PASSWORD: password } = process.env;
  if (!kid || !email || !password) throw new Error("Missing synthetic parent profile");
  await page.goto("/?lang=en");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  const id = randomUUID();
  const api = `/api/v1/documents/${id}`;
  const layout = "a3_split_division_v1";
  const parameters = { layout, operation: "division", topic_id: "A3" };
  await page.route(`**${api}`, (route) => route.fulfill({ json: {
    document_id: id, status: "awaiting_review", photo_status: "awaiting_parent_review",
    elapsed_seconds: 4, estimated_seconds: 5, draft_revision: 1, receipt: null,
    draft: { schema_version: "vision-extraction.v3", coverage: "complete", issues: [], items: [{
      ordinal: 1, kind: layout, dividend: 84, divisor: 4, left_part: 80, right_part: 4, topic_id: "A3",
      observed_left: "19", observed_right: "2", observed_total: "21", observed_mark: "correct",
    }] },
    topics: [], usable: [1], conflicts: [1], coverage_allows_confirmation: true,
  } }));
  await page.route(`**${api}/confirm`, (route) => {
    expect(route.request().postDataJSON()).toEqual({ draft_revision: 1, excluded: [] });
    return route.fulfill({ json: {
      kid_id: kid, receipt_id: randomUUID(), next_practice_date: "2026-12-17", confirmed_items: [{
        kind: layout, draft: { ...parameters, operands: [84, 4, 80, 4] }, answer: "19|2|21", observed_mark: "correct",
      }],
    } });
  });
  await page.route(`**${api}/result`, (route) => route.fulfill({ json: {
    status: "completed", correct_exercise_count: 12, committed_reward_summary: { mission_completion_amount: 10 },
    split_division: {
      parameters: { ...parameters, operands: [96, 4, 80, 16] },
      answers: ["19|5|24", "20|4|24"], outcome: "retry", solution: "20|4|24",
    },
  } }));
  await page.evaluate(({ kidId, doc }) => sessionStorage.setItem(`knowdom.worksheet.${kidId}`, doc), {
    kidId: kid, doc: id,
  });
  await page.reload();
  await page.getByRole("button", { name: "Worksheets" }).click();
  await page.getByRole("button", { name: "Review individual answers" }).click();
  const row = page.getByRole("listitem").filter({ hasText: "Division by splitting: 84 : 4" });
  await expect(row).toContainText("84 = 80 + 4");
  await expect(row).toContainText("First division: 19 · Second division: 2 · Total: 21");
  await expect(row).toContainText("The mark disagrees with the math.");
  const confirm = page.getByRole("button", { name: "Confirm worksheet" });
  const exclude = row.getByRole("checkbox", { name: "Exclude from practice" });
  await exclude.check();
  await expect(confirm).toHaveCount(0);
  await exclude.uncheck();
  await page.screenshot({ path: testInfo.outputPath("split-worksheet-review.png"), fullPage: true });
  await confirm.click();
  await page.getByRole("button", { name: "View practice result" }).click();
  await expect(page.getByRole("heading", { name: "Division by splitting from this worksheet" })).toHaveCount(1);
  await expect(page.getByText("Division by splitting: 96 : 4")).toBeVisible();
  await expect(page.getByText("Correct after retry", { exact: true })).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "First division: 19 · Second division: 5 · Total: 24" }))
    .toHaveCount(1);
  await page.screenshot({ path: testInfo.outputPath("split-worksheet-result.png"), fullPage: true });
});
