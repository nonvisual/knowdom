import type { Page, TestInfo } from "@playwright/test";

import { expect } from "../../shared/browserProof";

export async function repeatAfterLostStart(kid: Page, testInfo: TestInfo) {
  await kid.getByRole("button", { name: "Practise again" }).click();
  await expect(kid.getByRole("button", { name: "Fresh work" })).toBeDisabled();
  const reinforcement = kid.getByRole("button", { name: "Reinforcement" });
  await expect(reinforcement).toBeEnabled();
  await reinforcement.focus();
  await kid.screenshot({ path: testInfo.outputPath("mission-choice-reinforcement.png") });
  const awaitStart = () => kid.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/kid/missions"));
  let committed: unknown;
  await kid.route("**/kid/missions", async (route) => {
    const response = await route.fetch();
    committed = await response.json();
    await route.fulfill({ response, json: null });
  }, { times: 1 });
  const started = awaitStart();
  await reinforcement.click();
  const first = await started;
  expect(first.request().postDataJSON()).toEqual({ mission_type: "reinforcement" });
  expect(first.status()).toBe(201);
  expect(committed).toMatchObject({ sequence: 2, status: "started" });
  await expect(kid.getByRole("alert")).toBeVisible();
  const retrying = awaitStart();
  await reinforcement.click();
  const retry = await retrying;
  expect(retry.request().postDataJSON()).toEqual(first.request().postDataJSON());
  expect(retry.status()).toBe(200);
  expect(await retry.json()).toEqual(committed);
  expect(retry.request().headers()["idempotency-key"]).toBe(first.request().headers()["idempotency-key"]);
}

export async function finishPerfectPractice(kid: Page, count = 12) {
  const calculation = kid.getByRole("img", { name: /^\d.* \+ \d/ });
  const prompts: string[] = [];
  for (let exercise = 0; exercise < count; exercise++) {
    await expect(calculation).toBeVisible();
    const label = await calculation.getAttribute("aria-label");
    if (!label) throw new Error("Missing addition prompt");
    const operands = label.split(" + ").map((operand) => Number(operand.replaceAll(".", "")));
    prompts.push(operands.sort((left, right) => left - right).join("+"));
    await kid.getByLabel("Your answer", { exact: true }).fill(String(operands.reduce((a, b) => a + b, 0)));
    await kid.getByRole("button", { name: "Check answer", exact: true }).click();
    await expect(kid.getByText("Correct!", { exact: true })).toBeVisible();
    await kid.getByRole("button", { name: "Continue", exact: true }).click();
  }
  return prompts;
}
