import { expect, test, vi } from "vitest";

import { readNumericMission, submitNumericAnswer } from "./numericMission";

const layout = "a3_split_division_v1";
const fixture = {
  exercise_id: "00000000-0000-4000-8000-000000000001",
  phase: 1,
  parameters: { layout, topic_id: "A3", operation: "division", operands: [84, 4, 80, 4] },
};
const fields = { left: "19", right: "2", total: "21" };
const retry = { ...fixture, phase: 2, split_retry: { ...fields, wrong: "left" } };
const progress = (prompt: unknown) => ({ status: "started", prompt, reward: null });
const completed = { status: "completed", prompt: null, reward: null };
const verdict = {
  attempt_id: "00000000-0000-4000-8000-000000000002",
  exercise_id: fixture.exercise_id, ordinal: 2, verdict: "incorrect",
  rule_version: "split-division.v1", reveal_answer: "20|1|21", progress: completed,
};

test.each([
  { operands: [84, 0, 80, 4] },
  { operands: [85, 4, 80, 5] },
  { operands: [84, 4, 40, 4] },
  { operands: [84, 4, 4, 80] },
  { operands: [124, 4, 120, 4] },
  { operands: [84, 4, 84, 0] },
  { topic_id: "A4" },
  { operation: "addition" },
  { answer: "20|1|21" },
])("the public split prompt refuses invalid or private parameters (%j)", async (change) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(progress({
    ...fixture, parameters: { ...fixture.parameters, ...change },
  }))));
  try {
    await expect(readNumericMission("worksheet")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
});

test.each([
  { ...retry, phase: 1 },
  { ...retry, split_retry: undefined },
  { ...retry, split_retry: { ...retry.split_retry, wrong: "other" } },
  { ...retry, split_retry: { ...retry.split_retry, total: undefined } },
  { ...retry, parameters: { layout: "inline", operation: "division", operands: [84, 4] } },
])("working is present exactly on the matching split retry (%j)", async (prompt) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(progress(prompt))));
  try {
    await expect(readNumericMission("worksheet")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
});

test.each([
  [{}, true],
  [{ reveal_answer: "19|2|21" }, false],
  [{ reveal_answer: "20|1|22" }, false],
  [{ reveal_answer: "20|1" }, false],
  [{ reveal_answer: "21R0" }, false],
  [{ verdict: "correct" }, false],
  [{ rule_version: "quotient-remainder.v1" }, false],
  [{ exercise_id: verdict.attempt_id }, false],
  [{ ordinal: 1 }, false],
] as const)("reveal uses the frozen split and correct phase only (%j)", async (change, valid) => {
  const http = vi.fn()
    .mockResolvedValueOnce(Response.json(progress(retry)))
    .mockResolvedValueOnce(Response.json({ ...verdict, ...change }, { status: 201 }));
  vi.stubGlobal("fetch", http);
  try {
    const saved = await readNumericMission("worksheet");
    if (!saved.prompt) throw new Error("Missing retry.");
    expect(saved.prompt.split_retry).toEqual(retry.split_retry);
    const answer = { layout, ...fields } as const;
    const result = submitNumericAnswer("worksheet", saved.prompt, answer, "key", 750);
    if (valid) await expect(result).resolves.toMatchObject({ reveal_answer: "20|1|21", created: true });
    else await expect(result).rejects.toThrow();
    expect(JSON.parse(http.mock.calls[1][1].body)).toEqual({ answer, phase: 2, active_ms: 750 });
  } finally {
    vi.unstubAllGlobals();
  }
});

test("first failure preserves canonical child entries and cannot reveal the key", async () => {
  const response = { ...verdict, ordinal: 1, progress: progress(retry) };
  const http = vi.fn()
    .mockResolvedValueOnce(Response.json(progress(fixture)))
    .mockResolvedValueOnce(Response.json({ ...response, reveal_answer: null }, { status: 201 }))
    .mockResolvedValueOnce(Response.json(response, { status: 201 }));
  vi.stubGlobal("fetch", http);
  try {
    const saved = await readNumericMission("worksheet");
    if (!saved.prompt) throw new Error("Missing prompt.");
    expect(saved.prompt.split_retry).toBeUndefined();
    const answer = { layout, left: "+019", right: "02,0", total: "21" } as const;
    await expect(submitNumericAnswer("worksheet", saved.prompt, "21", "legacy")).rejects.toThrow();
    await expect(submitNumericAnswer("worksheet", saved.prompt, answer, "key")).resolves.toMatchObject({
      reveal_answer: null, progress: progress(retry),
    });
    await expect(submitNumericAnswer("worksheet", saved.prompt, answer, "key")).rejects.toThrow();
    expect(http).toHaveBeenCalledTimes(3);
  } finally {
    vi.unstubAllGlobals();
  }
});
