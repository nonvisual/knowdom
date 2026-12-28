import { expect, test, vi } from "vitest";

import { readNumericMission, type NumericPrompt } from "./numericMission";

const arithmetic = { layout: "inline", operation: "multiplication", blank_position: "result" } as const;
const hint = { kind: "hint", facts: [[4, 5, 20]] } as const;
const guided = {
  exercise_id: "00000000-0000-4000-8000-000000000004", phase: 1, remaining: 2,
  parameters: { ...arithmetic, operands: [4, 6] },
  recovery_stage: "guided", assistance: "hint", guidance: { kind: hint.kind, facts: [[4, 5, 20]] },
} satisfies NumericPrompt;

test.each([
  { ...guided, assistance: null },
  { ...guided, recovery_stage: "fresh" },
  { ...guided, guidance: null },
  { ...guided, guidance: { ...hint, facts: [[4, 5, 21]] } },
  { ...guided, guidance: { ...hint, facts: [[4, 6, 24]] } },
  { ...guided, guidance: { ...hint, facts: [[3, 5, 15]] } },
])("reject guidance that is not checked assistance for the current exercise (%j)", async (prompt) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json({ status: "started", prompt, reward: null })));
  try {
    await expect(readNumericMission("curriculum")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
});
