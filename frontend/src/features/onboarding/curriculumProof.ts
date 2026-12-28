import type { Page, TestInfo } from "@playwright/test";
import { launchSide } from "../../shared/practiceSlotsProof";

import { expect } from "../../shared/browserProof";

export async function visibleTask(kid: Page) {
  const task = kid.locator(".numeric-calculation");
  await expect(task).toBeVisible();
  return (await task.getAttribute("aria-label") ?? await task.innerText()).replaceAll(".", "");
}

export function visibleSkill(text: string) {
  if (text.startsWith("Compare ")) return "comparison";
  if (text.startsWith("Neighbouring ")) {
    if (text.includes("tens")) return "tens";
    return text.includes("hundreds") ? "hundreds" : "thousands";
  }
  if (text.includes(" + ")) return "addition";
  if (text.includes(" − ")) return "subtraction";
  return text.includes(":") ? "division" : "multiplication";
}

// Solve from the visible question, independently of the server's frozen key.
export async function answer(kid: Page, correct = true) {
  const text = await visibleTask(kid);
  const [a, b] = Array.from(text.matchAll(/\d+/g), (match) => Number(match[0]));
  const check = kid.getByRole("button", { name: "Check answer" });
  const skill = visibleSkill(text);
  let fact = text;
  if (skill === "comparison") {
    const sign = a < b ? "Less than" : a > b ? "Greater than" : "Equal to";
    const other = a === b ? "Less than" : "Equal to";
    await kid.getByRole("button", { name: correct ? sign : other }).click();
  } else if (skill === "tens" || skill === "hundreds" || skill === "thousands") {
    const step = { tens: 10, hundreds: 100, thousands: 1000 }[skill];
    const lower = Math.floor((a - 1) / step) * step;
    const upper = (Math.floor(a / step) + 1) * step;
    await kid.getByLabel("Lower neighbour").fill(String(correct ? lower : upper));
    await kid.getByLabel("Upper neighbour").fill(String(correct ? upper : lower));
    await check.click();
  } else {
    expect(text).toMatch(/^\d+ [·:+−] \d+$/);
    const value = { division: a / b, multiplication: a * b, addition: a + b, subtraction: a - b }[skill];
    if (skill === "division" || skill === "multiplication") {
      fact = [skill === "division" ? value : a, b].sort((x, y) => x - y).join("×");
    } else {
      expect(value).toBeGreaterThanOrEqual(0);
      expect(Math.max(value, a, b)).toBeLessThanOrEqual(1000);
      if (skill === "addition") fact = [a, b].sort((x, y) => x - y).join("+");
    }
    await kid.getByLabel("Your answer", { exact: true }).fill(String(correct ? value : value + 1));
    if (skill === "division") {
      await expect(kid.locator(".numeric-runner input")).toHaveCount(1);
      await expect(kid.locator(".numeric-runner")).not.toContainText(/remainder/i);
    }
    await check.click();
  }
  await expect(kid.getByText(correct ? /Correct!/ : /Try once more|The answer is:/)).toBeVisible();
  if (skill === "division") await expect(kid.locator(".numeric-runner")).not.toContainText(/R\s*0/);
  await kid.getByRole("button", { name: "Continue", exact: true }).click();
  return { fact, skill };
}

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
