import type { Page, TestInfo } from "@playwright/test";
import { answer, visibleSkill, visibleTask } from "../../shared/curriculumAnswerProof";
import { launchSide } from "../../shared/practiceSlotsProof";

import { expect } from "../../shared/browserProof";

export { answer, visibleSkill, visibleTask };

export async function checkGuide(kid: Page, skill: string) {
  for (const [kind, name] of [["hint", "Give me a hint"], ["example", "Show me an example"]]) {
    const saved = kid.waitForResponse((response) => response.url().endsWith("/help"));
    await kid.getByRole("button", { name }).click();
    const response = await (await saved).json();
    expect(response).toMatchObject({ kind, facts: [], guide: { skill } });
    if (kind === "hint") expect(response.guide.example ?? null).toBeNull();
    else expect(response.guide.example).toHaveLength(3);
  }
}

export async function proveNumberSkills(kid: Page, info: TestInfo) {
  await kid.bringToFront();
  await launchSide(kid, "mix", "en", 10);
  const guided = new Set<string>();
  const answers: string[] = [];
  for (let i = 0; i < 12; i++) {
    const task = await visibleTask(kid);
    const skill = visibleSkill(task);
    if (["comparison", "hundreds", "thousands"].includes(skill) && !guided.has(skill)) {
      await checkGuide(kid, skill);
      guided.add(skill);
      await kid.screenshot({ path: info.outputPath(`worksheet-teach-${skill}.png`), fullPage: true });
    }
    answers.push((await answer(kid)).skill);
  }
  expect([...guided].sort()).toEqual(["comparison", "hundreds", "thousands"]);
  expect(answers.filter((skill) => guided.has(skill))).toHaveLength(8);
  expect(answers).toContain("division");
  expect(answers).toContain("multiplication");
  await expect(kid.getByText(/Done for today!/)).toBeVisible();
}
