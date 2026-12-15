import { expect, test } from "vitest";

import { activeTime } from "./activeTime";

test.each([59_999, 60_000, 60_001, 150_000])("F-003 idle at %i ms", (delay) => {
  const timer = activeTime(0, true);
  timer.interact(delay);
  expect(timer.pause(delay + 200)).toBe(Math.min(delay, 60_000) + 200);
});

test("F-003 background, reload and repeated submission preserve only foreground time", () => {
  const timer = activeTime(20, true);
  timer.pause(520);
  const restored = activeTime(90_000, false, timer.pause(80_000));
  restored.interact(120_000);
  expect(restored.pause(121_000)).toBe(1500);
  expect(restored.pause(140_000)).toBe(1500);
});
