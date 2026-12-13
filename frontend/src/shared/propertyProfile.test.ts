import { createHash } from "node:crypto";

import fc from "fast-check";
import { expect, test } from "vitest";

import { fastProfile } from "./propertyProfile";

test("fast-check fast profile runs generated cases", () => {
  const draws: number[][] = [];
  fc.assert(fc.property(fc.array(fc.integer()), (values) => {
    draws.push(values);
    expect([...values].reverse().reverse()).toEqual(values);
  }), fastProfile);
  expect(draws).toHaveLength(fastProfile.numRuns ?? 0);
  const fingerprint = createHash("sha256").update(JSON.stringify(draws)).digest("hex");
  console.log(`fast-check sample fingerprint: ${fingerprint}`);
});
