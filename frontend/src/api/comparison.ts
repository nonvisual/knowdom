import { z } from "zod";

import type { components } from "./generated";

type Relation = NonNullable<components["schemas"]["ExtractedComparison"]["observed_sign"]>;
export const relation = z.enum(["<", "=", ">"] satisfies Relation[]);
const natural = z.int().min(0).max(10_000);
const parameters = {
  kind: z.literal("compare_natural"),
  version: z.literal(1),
  profile: z.literal("DE-BB-grade4.v1"),
  topic_id: z.literal("A9"),
  left: natural,
  right: natural,
};
export const comparison = z.strictObject(parameters);
export const comparisonPrompt = z.strictObject({
  ...parameters,
  interaction: z.strictObject({
    kind: z.literal("single_choice"),
    choices: z.tuple([z.literal("<"), z.literal("="), z.literal(">")]),
  }),
});
