import { z } from "zod";

import { practiceSkills } from "../shared/practiceSkills";
import { blankPosition, operands, operation } from "./arithmetic";
import { comparison } from "./comparison";
import type { paths } from "./generated";
import { neighbourPair, neighbourTask, observedPair } from "./neighbours";
import { request } from "./onboarding";
import { splitAttempt } from "./parentSplitDivision";
import { matchesSplitReveal, splitLayout, splitParameters, splitReveal } from "./splitDivision";

const history = "/api/v1/documents/practice-history";
const calendar = "/api/v1/documents/practice-calendar";
const duration = z.int().nonnegative().nullable();
const confirmed = "/api/v1/documents/confirmed";
const dailyResult = "/api/v1/documents/kids/{kid_id}/daily-result";
type Kid = paths[typeof history]["get"]["parameters"]["query"]["kid_id"];
const exercise = z.object({
  active_ms: duration,
  parameters: z.union([comparison, neighbourTask, splitParameters, z.object({
    kind: z.undefined().optional(), operation, operands, blank_position: blankPosition,
    layout: z.enum(["inline", "column"]).optional(),
  })]),
  answers: z.array(z.string().min(1)).max(2),
  outcome: z.enum(["first", "retry", "revealed", "pending"]),
  assistance: z.enum(["hint", "example"]).nullish(),
  solution: z.string().nullable(),
  ordinary_review: z.boolean().default(false),
}).refine(({ parameters, outcome, answers, solution }) => {
  if (parameters.kind === "neighbouring_multiples" && (
    answers.some((value) => !observedPair.safeParse(value).success) ||
    (solution !== null && !neighbourPair.safeParse(solution).success)
  )) return false;
  if (parameters.kind === undefined && parameters.layout === splitLayout && (
    answers.some((value) => !splitAttempt.safeParse(value).success) ||
    (solution !== null && (!splitReveal.safeParse(solution).success || !matchesSplitReveal(parameters, solution)))
  )) return false;
  if (outcome === "pending") return answers.length <= 1 && solution === null;
  return solution !== null && answers.length === (outcome === "first" ? 1 : 2);
}).transform((item) => {
  if (item.outcome === "pending" || item.outcome === "revealed" || !item.assistance) return item;
  // Only the fact breakdown shows the answer to the current question.
  const showedAnswer = item.assistance === "example" && item.parameters.kind === undefined
    && (item.parameters.operation === "multiplication" || item.parameters.operation === "division");
  return { ...item, outcome: showedAnswer ? "revealed" as const : "assisted" as const };
});
const session = z.object({
  active_ms: duration,
  mission_id: z.uuid(),
  practice_date: z.iso.date(),
  sequence: z.int().positive(),
  status: z.enum(["started", "completed", "expired"]),
  lesson_kind: z.enum(["daily", "worksheet", "voluntary", "extra", "side"]),
  side_mode: z.enum(["mixed", "topic", "retry"]).nullable(),
  side_minutes: z.union([z.literal(5), z.literal(10)]).nullable(),
  side_skill: z.enum(practiceSkills).nullable(),
  coins: z.int().nonnegative().nullable(),
  exercises: z.array(exercise).min(1),
}).refine((value) => value.status !== "completed" ||
  (value.coins !== null && value.exercises.every((item) => item.outcome !== "pending")))
  .refine(({ lesson_kind, side_mode, side_minutes, side_skill }) => lesson_kind === "side"
    ? side_mode !== null && side_minutes !== null && (side_mode === "topic") === (side_skill !== null)
    : side_mode === null && side_minutes === null && side_skill === null);
const previous = z.object({ document_id: z.uuid(), confirmed_at: z.iso.datetime({ offset: true }) });

export type Session = z.infer<typeof session>;

const count = z.int().min(0).max(18);
const daily = z.object({
  mission_id: z.uuid(), practice_date: z.iso.date(), independent: count, assisted: count, revealed: count,
}).refine((value) => [6, 12, 18].includes(value.independent + value.assisted + value.revealed));

export async function readDailyResult(token: string, kid: paths[typeof dailyResult]["get"]["parameters"]["path"]["kid_id"]) {
  return daily.nullable().parse(await request(dailyResult.replace("{kid_id}", encodeURIComponent(kid)), {
    headers: { Authorization: `Bearer ${token}` },
  }));
}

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

const topic = z.enum(["A2", "A3", "A4", "A5", "A6"]);
const observation = z.object({
  kind: z.enum(["solved", "finished", "first", "help", "offOne", "offTen", "remainder",
    "improved", "declined", "endingUp", "endingDown", "days", "morning", "afternoon",
    "evening", "seconds"]),
  operation: operation.nullable(),
  topic_id: topic.nullish(),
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

const advice = z.object({
  target_date: z.iso.date(),
  observed_days: z.int().min(0).max(30),
  measured_days: z.int().min(0).max(30),
  baseline_minutes: duration,
  reason: z.enum(["sparse", "zero", "noTopic"]).nullable(),
  direction: z.enum(["more", "same", "less"]).nullable(),
  minutes: z.int().min(1).max(10).nullable(),
  focus: topic.nullable(),
  topics: z.array(z.object({
    topic_id: topic, minutes: z.int().positive(), exercises: z.int().positive(),
    help_count: z.int().nonnegative(), help_sessions: z.int().nonnegative(),
  })).max(2),
  usual_time: z.object({
    period: z.enum(["morning", "afternoon", "evening"]),
    starts: z.int().positive(), total_starts: z.int().positive(), dates: z.int().min(3),
  }).nullable(),
}).refine(({ reason, direction, minutes, topics }) => reason !== null
  ? direction === null && minutes === null && topics.length === 0
  : direction !== null && minutes === topics.reduce((sum, item) => sum + item.minutes, 0));
export type Advice = z.infer<typeof advice>;

const progress = z.object({
  updating: z.boolean(), observations: z.array(observation), through_practice_date: z.iso.date().nullable(),
  through_sequence: z.int().positive().nullable(),
  through_mission_id: z.uuid().nullable(), advice: advice.nullable(), tomorrow: z.iso.date(),
});
export type Progress = z.infer<typeof progress>;

export async function readProgress(token: string, kid: Kid, locale: "de" | "en") {
  const result = await load("/api/v1/documents/progress", token, { kid_id: kid, locale });
  return progress.parse(result);
}

const archive = z.object({
  entries: z.array(z.object({
    mission_id: z.uuid(), day: z.iso.date(), created_at: z.iso.datetime({ offset: true }),
    observations: z.array(observation), advice: advice.nullable(),
  })).max(12),
  has_older: z.boolean(),
});

export async function readProgressArchive(token: string, kid: Kid, locale: "de" | "en", page: number) {
  const result = await load("/api/v1/documents/progress-archive", token, { kid_id: kid, locale, page: String(page) });
  return archive.parse(result);
}
