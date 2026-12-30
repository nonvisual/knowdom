import fc from "fast-check";
import { expect, test } from "vitest";

import { placeValueSteps } from "./placeValueSteps";

test("addition splits hundreds, tens and ones and shows a hundred and ten bridge", () => {
  expect(placeValueSteps([287, 138, 425], "addition")).toEqual({
    parts: [100, 30, 8],
    groups: [
      { bridge: null, moves: [[287, 100, 387]] },
      { bridge: { whole: 30, amounts: [13, 10, 7], target: 400 },
        moves: [[387, 13, 400], [400, 10, 410], [410, 7, 417]] },
      { bridge: { whole: 8, amounts: [3, 5], target: 420 }, moves: [[417, 3, 420], [420, 5, 425]] },
    ],
  });
});

test("subtraction bridges through a zero in the tens place, handles exact boundaries, and reaches zero", () => {
  expect(placeValueSteps([208, 48, 160], "subtraction")).toEqual({
    parts: [40, 8], groups: [
      { bridge: { whole: 40, amounts: [8, 30, 2], target: 200 }, moves: [[208, 8, 200], [200, 30, 170], [170, 2, 168]] },
      { bridge: null, moves: [[168, 8, 160]] },
    ],
  });
  expect(placeValueSteps([104, 104, 0], "subtraction")?.groups).toEqual([
    { bridge: null, moves: [[104, 100, 4]] }, { bridge: null, moves: [[4, 4, 0]] },
  ]);
  expect(placeValueSteps([100, 6, 94], "subtraction")?.groups).toEqual([{ bridge: null, moves: [[100, 6, 94]] }]);
  expect(placeValueSteps([100, 0, 100], "addition")).toEqual({ parts: [], groups: [] });
  expect(placeValueSteps([100, 0, 101], "addition")).toBeNull();
});

test("each part and bridge accounts for the verified operands and every move is exact", () => {
  fc.assert(fc.property(fc.integer({ min: 0, max: 1000 }), fc.integer({ min: 0, max: 1000 }), (a, b) => {
    const low = Math.min(a, b);
    const high = Math.max(a, b);
    for (const [operation, left, right, result] of [
      ["addition", low, high - low, high],
      ["subtraction", high, low, high - low],
    ] as const) {
      const plan = placeValueSteps([left, right, result], operation)!;
      expect(plan.parts.reduce((sum, part) => sum + part, 0)).toBe(right);
      let total = left;
      for (const [index, { bridge, moves }] of plan.groups.entries()) {
        expect(moves.reduce((sum, [, amount]) => sum + amount, 0)).toBe(plan.parts[index]);
        if (bridge) {
          expect(bridge.target % 10).toBe(0);
          expect(moves[0][2]).toBe(bridge.target);
        }
        for (const [before, amount, after] of moves) {
          expect(before).toBe(total);
          expect(amount).toBeGreaterThan(0);
          expect(after).toBe(operation === "addition" ? before + amount : before - amount);
          expect(after).toBeGreaterThanOrEqual(0);
          total = after;
        }
      }
      expect(total).toBe(result);
    }
  }));
});
