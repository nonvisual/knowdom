import { z } from "zod";

import { operands, operation } from "./arithmetic";
import type { paths } from "./generated";
import { request } from "./onboarding";

const history = "/api/v1/documents/practice-history";
const calendar = "/api/v1/documents/practice-calendar";
const duration = z.int().nonnegative().nullable();
const confirmed = "/api/v1/documents/confirmed";
type Kid = paths[typeof history]["get"]["parameters"]["query"]["kid_id"];
const exercise = z.object({
  active_ms: duration,
  parameters: z.object({ operation, operands }),
  answers: z.array(z.string().min(1)).max(2),
  outcome: z.enum(["first", "retry", "revealed", "pending"]),
  solution: z.string().nullable(),
}).refine(({ outcome, answers, solution }) => {
  if (outcome === "pending") return answers.length <= 1 && solution === null;
  return solution !== null && answers.length === (outcome === "first" ? 1 : 2);
});
const session = z.object({
  active_ms: duration,
  mission_id: z.uuid(),
  practice_date: z.iso.date(),
  sequence: z.int().positive(),
  status: z.enum(["started", "completed", "expired"]),
  coins: z.int().nonnegative().nullable(),
  exercises: z.array(exercise).min(1),
}).refine((value) => value.status !== "completed" ||
  (value.coins !== null && value.exercises.every((item) => item.outcome !== "pending")));
const previous = z.object({ document_id: z.uuid(), confirmed_at: z.iso.datetime({ offset: true }) });

export type Session = z.infer<typeof session>;

async function load(path: keyof paths, token: string, params: Record<string, string>) {
  return request(`${path}?${new URLSearchParams(params)}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export async function readSessions(token: string, kid: Kid, recent: boolean) {
  return z.array(session).parse(await load(history, token, { kid_id: kid, recent: String(recent) }));
}

export async function readConfirmed(token: string, kid: Kid) {
  return z.array(previous).parse(await load(confirmed, token, { kid_id: kid }));
}

export async function readCalendar(token: string, kid: Kid) {
  const day = z.object({ day: z.iso.date(), sessions: z.int().nonnegative(), active_ms: duration });
  return z.array(day).length(30).parse(await load(calendar, token, { kid_id: kid }));
}

const observation = z.object({
  kind: z.enum(["solved", "finished", "first", "help", "offOne", "offTen", "remainder",
    "improved", "declined", "endingUp", "endingDown", "days", "morning", "afternoon",
    "evening", "seconds"]),
  operation: operation.nullable(),
  topic_id: z.enum(["A2", "A3", "A4", "A5", "A6"]).nullish(),
  count: z.int().nonnegative(), total: z.int().positive(), sessions: z.int().positive(),
  previous: duration, previous_total: duration, previous_sessions: duration,
  band: z.object({
    layout: z.enum(["inline", "column"]),
    operand_digits: z.array(z.int().min(1).max(5)).min(2).max(3),
    feature: z.enum(["carry", "noCarry", "borrow", "noBorrow", "regroup", "noRegroup", "remainder", "noRemainder"]),
    quotient_digits: z.int().min(1).max(5).nullable(),
  }).nullish(),
});
export type Observation = z.infer<typeof observation>;

const progress = z.object({
  updating: z.boolean(), observations: z.array(observation), through_practice_date: z.iso.date().nullable(),
  through_sequence: z.int().positive().nullable(),
});
export type Progress = z.infer<typeof progress>;

export async function readProgress(token: string, kid: Kid, locale: "de" | "en") {
  const result = await load("/api/v1/documents/progress", token, { kid_id: kid, locale });
  return progress.parse(result);
}
