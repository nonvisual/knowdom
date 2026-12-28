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

export function routineFromForm(form: FormData) {
  return practiceRoutineSchema.safeParse({
    weekdays: form.getAll("practice-weekdays").map(Number),
    minutes: Number(form.get("practice-minutes")),
  });
}
