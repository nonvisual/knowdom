import { z } from "zod";

import { matchesSplitReveal, splitNumber, splitParameters, splitReveal } from "./splitDivision";

export const worksheetQuotient = z.string().regex(/^[0-9]{1,6}$/);
export const splitAttempt = z.string().max(64).refine((value) => {
  const parts = value.split("|");
  return parts.length === 3 && parts.every((part) => splitNumber.safeParse(part).success);
});

export const completedSplitDivision = z.object({
  parameters: splitParameters,
  answers: z.array(splitAttempt).min(1).max(2),
  outcome: z.enum(["first", "retry", "revealed"]),
  solution: splitReveal,
}).refine(({ parameters, solution, answers, outcome }) =>
  matchesSplitReveal(parameters, solution) && answers.length === (outcome === "first" ? 1 : 2));
