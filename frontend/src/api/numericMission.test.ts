import { expect, test, vi } from "vitest";

import { readNumericMission, requestDailyHelp, type NumericPrompt } from "./numericMission";

const arithmetic = { layout: "inline", operation: "multiplication", blank_position: "result" } as const;
const hint = { kind: "hint", facts: [[4, 5, 20]] } as const;
const guided = {
  exercise_id: "00000000-0000-4000-8000-000000000004", phase: 1, remaining: 2,
  parameters: { ...arithmetic, operands: [4, 6] },
  recovery_stage: "guided", assistance: "hint", guidance: { kind: hint.kind, facts: [[4, 5, 20]] },
} satisfies NumericPrompt;

const example = { kind: "example", facts: [[4, 5, 20], [4, 1, 4], [4, 6, 24]] } as const;
const ordinary = { ...guided, recovery_stage: null };
const division = { ...ordinary, parameters: { ...arithmetic, operation: "division", operands: [48, 4] } } as const;
const divisionHint = { kind: "hint", facts: [[4, 10, 40]] } as const;
const mental = {
  ...ordinary, parameters: { ...arithmetic, operation: "addition", operands: [37, 25] },
};
const mentalHint = { kind: "hint", facts: [], guide: { skill: "addition", example: null } } as const;
const mentalExample = { kind: "example", facts: [], guide: { skill: "addition", example: [46, 27, 73] } } as const;
const saved = (prompt: unknown) => ({ status: "started", prompt, reward: null });
const committed = { amount: 13, balance_after: 113 };
const completed = (reward: unknown) => ({ status: "completed", prompt: null, reward });

test.each([
  committed,
  { ...committed, bonus: null, bonus_amount: null },
  { ...committed, bonus: "improved", bonus_amount: 3 },
  { amount: 11, balance_after: 111, bonus: "improved", bonus_amount: 1 },
  { amount: 12, balance_after: 112, bonus: "perfect", bonus_amount: 2 },
  { amount: 0, balance_after: 100, bonus: "none", bonus_amount: 0 },
])("restore committed bonus details and allow legacy results (%j)", async (reward) => {
  const result = completed(reward);
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(result)));
  try {
    await expect(readNumericMission("curriculum")).resolves.toEqual(result);
  } finally {
    vi.unstubAllGlobals();
  }
});

test.each([
  { ...committed, bonus: "mastery", bonus_amount: 3 },
  { ...committed, bonus: "improved", bonus_amount: -1 },
  { ...committed, bonus: "perfect", bonus_amount: 1.5 },
  { ...committed, bonus: "improved", bonus_amount: 4 },
  { ...committed, amount: 2, bonus: "improved", bonus_amount: 3 },
  { ...committed, bonus: "none", bonus_amount: 3 },
  { ...committed, bonus_amount: 3 },
])("reject malformed or contradictory committed bonus details (%j)", async (reward) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(completed(reward))));
  try {
    await expect(readNumericMission("curriculum")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
});

test.each([
  ordinary,
  { ...ordinary, phase: 2 },
  { ...ordinary, assistance: "example", guidance: example },
  { ...ordinary, recovery_stage: "fresh" },
  { ...ordinary, recovery_stage: "familiar", assistance: "example", guidance: example },
  { ...division, guidance: divisionHint },
  { ...mental, guidance: mentalHint },
  { ...mental, assistance: "example", recovery_stage: "guided", guidance: mentalExample },
  { ...guided, assistance: "example", guidance: example },
  { ...guided, assistance: "example" }, // older automatic anchor alongside saved explicit help
  { ...ordinary, guidance: null }, // older writer did not return ordinary saved help
])("restore only validated guidance on the matching prompt (%j)", async (prompt) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(saved(prompt))));
  try {
    await expect(readNumericMission("curriculum")).resolves.toMatchObject(saved(prompt));
  } finally {
    vi.unstubAllGlobals();
  }
});

test.each([
  { ...guided, assistance: null },
  { ...guided, guidance: null },
  { ...guided, guidance: { ...hint, facts: [[4, 5, 21]] } },
  { ...guided, guidance: { ...hint, facts: [[4, 6, 24]] } },
  { ...guided, guidance: { ...hint, facts: [[3, 5, 15]] } },
  { ...guided, guidance: example },
  { ...ordinary, guidance: example },
  { ...ordinary, assistance: "example" },
  { ...ordinary, guidance: { ...hint, facts: [[4, 0, 0]] } },
  { ...ordinary, guidance: { ...hint, answer: "24" } },
  { ...ordinary, assistance: "example", guidance: { ...example, facts: [[4, 5, 20], [4, 2, 8], [4, 7, 28]] } },
  { ...ordinary, assistance: "example", guidance: { ...example, facts: [[4, 5, 20], [4, 1, 3], [4, 6, 24]] } },
  { ...division, guidance: { ...hint, facts: [[4, 3, 12]] } }, // anchor product is the quotient
  { ...mental, assistance: "example", guidance: { ...mentalExample, guide: { skill: "addition", example: [38, 24, 62] } } },
  { ...mental, guidance: { ...mentalHint, guide: { skill: "addition", example: [37, 25, 62] } } },
  { ...mental, recovery_stage: "guided", guidance: mentalHint },
])("reject guidance that is not checked assistance for the current exercise (%j)", async (prompt) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(saved(prompt))));
  try {
    await expect(readNumericMission("curriculum")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
});

test("the explicit hint response cannot expose the answer even if progress is valid", async () => {
  const task = { ...ordinary, assistance: null, guidance: null };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json({
    kind: "hint", facts: [[4, 6, 24]], progress: saved(ordinary),
  })));
  try {
    await expect(requestDailyHelp("curriculum", task, "hint", "request")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
});
