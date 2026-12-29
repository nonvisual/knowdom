import { z } from "zod";

export const weekdays = [1, 2, 3, 4, 5, 6, 7] as const;
export const practiceMinutes = [5, 10, 15] as const;

export const practiceRoutineSchema = z.strictObject({
  weekdays: z.array(z.literal(weekdays)).min(1).max(weekdays.length)
    .refine((days) => new Set(days).size === days.length),
  minutes: z.literal(practiceMinutes),
});

export type PracticeRoutine = z.infer<typeof practiceRoutineSchema>;
export const defaultRoutine: PracticeRoutine = { weekdays: [...weekdays], minutes: 10 };
export const practiceLimitSchema = z.int().min(5).max(1440);
const evidenceSchema = z.strictObject({
  unfinished: z.int(),
  considered: z.int(),
  latest_unfinished: z.iso.date(),
});

export const recommendationSchema = z.strictObject({
  minutes: z.literal(practiceMinutes),
  choices: z.array(z.literal(practiceMinutes)).min(1),
  reason: z.enum(["starting", "current", "within_limit", "unfinished"]),
  evidence: evidenceSchema.nullable(),
});

export const practicePlanSchema = z.strictObject({
  routine: practiceRoutineSchema,
  limit_minutes: practiceLimitSchema,
  version: z.int().nonnegative(),
  recommendation: recommendationSchema,
});
export type PracticePlan = z.infer<typeof practicePlanSchema>;
export type PlanRecommendation = z.infer<typeof recommendationSchema>;

const planSelectionSchema = practiceRoutineSchema.extend({ limit_minutes: practiceLimitSchema })
  .refine((value) => value.minutes <= value.limit_minutes);
const confirmationSchema = z.intersection(planSelectionSchema, z.object({
  version: z.int().nonnegative(),
  evidence: evidenceSchema.nullable(),
}));
export type PlanConfirmation = z.infer<typeof confirmationSchema>;

function planSelection(form: FormData) {
  return {
    weekdays: form.getAll("practice-weekdays").map(Number),
    minutes: Number(form.get("practice-minutes")),
    limit_minutes: Number(form.get("practice-limit")),
  };
}

export function startingPlanFromForm(form: FormData) {
  return planSelectionSchema.safeParse(planSelection(form));
}

export function confirmedPlanFromForm(form: FormData) {
  return confirmationSchema.safeParse({
    ...planSelection(form),
    version: form.has("plan-version") ? Number(form.get("plan-version")) : undefined,
    evidence: form.has("plan-evidence-day") ? {
      latest_unfinished: form.get("plan-evidence-day"),
      unfinished: Number(form.get("plan-unfinished")),
      considered: Number(form.get("plan-considered")),
    } : null,
  });
}
