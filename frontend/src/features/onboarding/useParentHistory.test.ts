import { expect, test } from "vitest";

import type { Progress } from "../../api/parentHistory";
import { isProgressUpdating } from "./useParentHistory";

test("F-012 parent summary detects an older mission even on the same day", () => {
  const summary: Progress = {
    updating: false, observations: [], through_practice_date: "2026-12-15", through_sequence: 2,
  };
  expect(isProgressUpdating(summary, { practice_date: "2026-12-15", sequence: 3 })).toBe(true);
  expect(isProgressUpdating(summary, { practice_date: "2026-12-15", sequence: 2 })).toBe(false);
  expect(isProgressUpdating(summary, { practice_date: "2026-12-15", sequence: 1 })).toBe(false);
  expect(isProgressUpdating(summary, { practice_date: "2026-12-16", sequence: 1 })).toBe(true);
});
