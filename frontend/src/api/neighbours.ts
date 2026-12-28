import { z } from "zod";

export const worksheetNeighbourStep = z.union([z.literal(100), z.literal(1000)]);
export const observedNumber = z.int().min(0).max(99_999);
export const worksheetNeighbourTask = z.strictObject({
  kind: z.literal("neighbouring_multiples"),
  version: z.literal(1),
  profile: z.literal("DE-BB-grade4.v1"),
  topic_id: z.literal("A9"),
  target: z.int().min(1).max(9999),
  step: worksheetNeighbourStep,
});
export const neighbourTask = worksheetNeighbourTask.extend({
  step: z.union([z.literal(10), worksheetNeighbourStep]),
});
export const observedPair = z.string().regex(/^[0-9]{1,5}\|[0-9]{1,5}$/);
export const neighbourPair = observedPair.refine((value) =>
  value.split("|").every((part) => Number(part) <= 10_000));
