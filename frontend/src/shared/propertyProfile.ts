import fc from "fast-check";

export const fastProfile: fc.Parameters<unknown> = {
  seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? "23"),
  numRuns: 25,
};
