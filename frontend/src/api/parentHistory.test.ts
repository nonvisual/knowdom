import { afterEach, expect, test, vi } from "vitest";

import { readDailyResult, readSessions } from "./parentHistory";

const id = "00000000-0000-4000-8000-000000000001";
const main = { lesson_kind: "daily", side_mode: null, side_minutes: null, side_skill: null };
const neighbour = {
  parameters: {
    kind: "neighbouring_multiples", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9",
    target: 9999, step: 100,
  },
  active_ms: null, answers: ["9900|10001", "99999|10000"], solution: "9900|10000", outcome: "revealed",
};
const comparison = {
  parameters: {
    kind: "compare_natural", version: 1, profile: "DE-BB-grade4.v1", topic_id: "A9", left: 1, right: 2,
  },
  active_ms: null, answers: ["="], solution: "<", outcome: "pending",
};
const arithmetic = {
  parameters: { operation: "addition", operands: [4, 5] },
  active_ms: null, answers: ["9"], solution: "9", outcome: "first",
};

function history(exercise: typeof neighbour) {
  vi.stubGlobal("fetch", () => Response.json([{
    ...main, mission_id: id, practice_date: "2026-12-18", sequence: 1, status: "started", active_ms: null, coins: null,
    exercises: [exercise, { ...comparison, solution: null }, arithmetic],
  }]));
  return readSessions("synthetic-token", id, false);
}

afterEach(() => vi.unstubAllGlobals());

test("daily history never labels a helped first submission as independent", async () => {
  const first = { ...arithmetic, parameters: { operation: "multiplication", operands: [3, 3] } };
  vi.stubGlobal("fetch", () => Response.json([{
    ...main, mission_id: id, practice_date: "2026-12-18", sequence: 1, status: "started", active_ms: null, coins: null,
    exercises: [first, { ...first, assistance: "hint" }, { ...first, assistance: "example" },
      { ...first, outcome: "pending", answers: [], solution: null, assistance: "hint" }],
  }]));
  const [session] = await readSessions("synthetic-token", id, true);
  expect(session.exercises.map((row) => row.outcome)).toEqual(["first", "assisted", "revealed", "pending"]);
});

test("a separate worked example counts as help unless the answer was actually revealed", async () => {
  vi.stubGlobal("fetch", () => Response.json([{
    ...main, mission_id: id, practice_date: "2026-12-18", sequence: 1, status: "started", active_ms: null, coins: null,
    exercises: [
      { ...comparison, answers: ["<"], outcome: "first", assistance: "example" },
      { ...neighbour, answers: ["9900|10000"], outcome: "first", assistance: "example" },
      { ...neighbour, parameters: { ...neighbour.parameters, step: 10 }, answers: ["9990|10000"],
        solution: "9990|10000", outcome: "first", assistance: "example" },
      { ...arithmetic, assistance: "example" },
      { ...arithmetic, parameters: { operation: "subtraction", operands: [14, 5] }, assistance: "example" },
      { ...neighbour, assistance: "example" },
    ],
  }]));
  const [session] = await readSessions("synthetic-token", id, true);
  expect(session.exercises.map((row) => row.outcome))
    .toEqual(["assisted", "assisted", "assisted", "assisted", "assisted", "revealed"]);
});

test("a daily result must account for every exercise exactly once", async () => {
  const result = { mission_id: id, practice_date: "2026-12-18", independent: 9, assisted: 1, revealed: 2 };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json(result))
    .mockResolvedValueOnce(Response.json({ ...result, independent: 10 })));
  expect(await readDailyResult("synthetic-token", id)).toEqual(result);
  await expect(readDailyResult("synthetic-token", id)).rejects.toThrow();
});

test("history preserves a side topic and rejects purpose fields inconsistent with the mission", async () => {
  const side = {
    lesson_kind: "side", side_mode: "topic", side_minutes: 5, side_skill: "division",
    mission_id: id, practice_date: "2026-12-18", sequence: 2, status: "started",
    active_ms: null, coins: null, exercises: [arithmetic],
  };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json([side]))
    .mockResolvedValueOnce(Response.json([{ ...side, lesson_kind: "daily" }]))
    .mockResolvedValueOnce(Response.json([{ ...side, side_skill: null }])));
  expect(await readSessions("synthetic-token", id, true)).toMatchObject([{
    lesson_kind: "side", side_mode: "topic", side_minutes: 5, side_skill: "division",
  }]);
  await expect(readSessions("synthetic-token", id, true)).rejects.toThrow();
  await expect(readSessions("synthetic-token", id, true)).rejects.toThrow();
});

test("F-002 accepts five-digit neighbour submissions without losing their arithmetic or comparison siblings", async () => {
  const [session] = await history(neighbour);
  expect(session.exercises.map(({ answers, solution }) => [answers, solution])).toEqual([
    [["9900|10001", "99999|10000"], "9900|10000"], [["="], null], [["9"], "9"],
  ]);
});

test.each([
  { solution: "9900|10001" },
  { solution: "10001|10000" },
  { answers: ["9900|100000", "99999|10000"] },
  { answers: ["9900|", "99999|10000"] },
  { answers: ["9900|10001", "99999|10000|0"] },
  { answers: ["9900|10001"], outcome: "pending" },
])("F-002 still rejects malformed neighbour history: %j", async (changes) => {
  await expect(history({ ...neighbour, ...changes })).rejects.toThrow();
});
