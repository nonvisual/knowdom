import { afterEach, expect, test, vi } from "vitest";

import { readSessions } from "./parentHistory";

const id = "00000000-0000-4000-8000-000000000001";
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
    mission_id: id, practice_date: "2026-12-18", sequence: 1, status: "started", active_ms: null, coins: null,
    exercises: [exercise, { ...comparison, solution: null }, arithmetic],
  }]));
  return readSessions("synthetic-token", id, false);
}

afterEach(() => vi.unstubAllGlobals());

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
