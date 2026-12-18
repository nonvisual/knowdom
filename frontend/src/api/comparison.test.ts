import { describe, expect, it } from "vitest";

import { comparison, comparisonPrompt } from "./comparison";

const task = {
  kind: "compare_natural", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9",
  left: 0, right: 10000,
};
const interaction = { kind: "single_choice", choices: ["<", "=", ">"] };

describe("F-013 comparison public contract", () => {
  it("keeps the approved edges and all three choices", () => {
    expect(comparison.parse(task)).toEqual(task);
    expect(comparisonPrompt.parse({ ...task, interaction })).toEqual({ ...task, interaction });
  });

  it.each([
    { version: 2 },
    { kind: "unknown" },
    { profile: "DE-BB-grade3.v1" },
    { left: -1 },
    { right: 10001 },
    { answer_key: "<" },
    { interaction: { ...interaction, choices: ["<", "=", "?"] } },
    { interaction: { ...interaction, choices: ["<", ">"] } },
    { interaction: { ...interaction, answer: "<" } },
  ])("rejects malformed or revealing prompt %j", (change) => {
    expect(comparisonPrompt.safeParse({ ...task, interaction, ...change }).success).toBe(false);
  });
});
