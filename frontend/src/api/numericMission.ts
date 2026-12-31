import { z } from "zod";

import { neighbourSteps } from "../shared/practiceSkills";

import { blankPosition, numericResult, operands, operation } from "./arithmetic";
import { comparisonPrompt, relation } from "./comparison";
import type { components, paths } from "./generated";
import { neighbourPair, neighbourTask } from "./neighbours";
import { request, requestResponse } from "./onboarding";
import {
  canonicalSplitNumber, matchesSplitReveal, splitAnswer, splitLayout, splitParameters, splitRetry, splitReveal, type SplitAnswer,
} from "./splitDivision";

type Submit = paths["/api/v1/kid/missions/{mission_id}/exercises/{exercise_id}/attempts"]["post"];
type Defer = paths["/api/v1/kid/missions/{mission_id}/exercises/{exercise_id}/defer"]["post"];
type Report = paths["/api/v1/kid/missions/{mission_id}/attempts/{attempt_id}/dispute"]["post"];
type ReportBody = Report["requestBody"]["content"]["application/json"];
export const reportReason = z.enum(["answer", "wording", "rule"] satisfies ReportBody["reason"][]);
const phase = z.union([z.literal(1), z.literal(2)]);
type CommittedReward = components["schemas"]["CommittedReward"];
type Material = NonNullable<CommittedReward["material"]>;
const reward = z.object({
  amount: z.int().nonnegative(), balance_after: z.int().nonnegative(),
  material: z.enum(["new", "mixed", "review"] satisfies Material[]).nullish(),
  bonus: z.enum(["improved", "perfect", "none"] satisfies NonNullable<CommittedReward["bonus"]>[]).nullish(),
  bonus_amount: z.int().min(0).max(3).nullish(),
}).refine(({ amount, bonus, bonus_amount }) =>
  !bonus_amount || (bonus_amount <= amount && (bonus === "improved" || bonus === "perfect")));
const factor = z.int().min(0).max(99999);
const whole = z.int().min(0).max(10_000);
const order = z.union([z.literal(-1), z.literal(0), z.literal(1)]);
const comparisonExample = z.tuple([whole, whole, order])
  .refine(([left, right, sign]) => Math.sign(left - right) === sign);
function neighbourGuide<S extends keyof typeof neighbourSteps>(skill: S) {
  const step = neighbourSteps[skill];
  return z.strictObject({
    skill: z.literal(skill),
    example: z.tuple([whole, z.int().min(1).max(9999), whole])
      .refine(([lower, target, upper]) => lower % step === 0 && upper % step === 0
        && lower < target && target <= lower + step && upper > target && target >= upper - step)
      .nullable(),
  });
}
function mentalGuide<S extends "addition" | "subtraction">(skill: S) {
  const operand = z.int().min(0).max(1000);
  return z.strictObject({
    skill: z.literal(skill),
    example: z.tuple([operand, operand, operand])
      .refine(([left, right, answer]) => answer === (skill === "addition" ? left + right : left - right))
      .nullable(),
  });
}
const checkedGuide = z.discriminatedUnion("skill", [
  z.strictObject({ skill: z.literal("comparison"), example: comparisonExample.nullable() }),
  neighbourGuide("tens"), neighbourGuide("hundreds"), neighbourGuide("thousands"),
  mentalGuide("addition"), mentalGuide("subtraction"),
]);
export type DailyGuide = z.infer<typeof checkedGuide>;
const help = z.strictObject({
  kind: z.enum(["hint", "example"]),
  facts: z.array(z.tuple([factor, factor, z.int().nonnegative()])).max(3),
  guide: checkedGuide.nullish(),
});
export type DailyHelp = z.infer<typeof help>;
const promptParameters = z.union([
    comparisonPrompt,
    neighbourTask,
    splitParameters,
    z.object({
      kind: z.undefined().optional(), layout: z.enum(["column", "inline"]), operation, operands,
      blank_position: blankPosition,
    }).refine((row) => {
      if (row.blank_position !== "result") {
        return row.operation === "addition" && row.layout === "inline"
          && row.operands.length === 2 && row.operands[0] <= row.operands[1];
      }
      return row.operation === "addition" || (row.operands.length === 2
        && (row.operation !== "division" || row.operands[1] !== 0));
    }),
]);
type RecoveryStage = NonNullable<components["schemas"]["NumericPrompt"]["recovery_stage"]>;
const prompt = z.object({
  assistance: help.shape.kind.nullish(),
  exercise_id: z.uuid(),
  remaining: z.int().min(1).max(18).optional(),
  phase,
  parameters: promptParameters,
  split_retry: splitRetry.nullish(),
  ordinary_review: z.boolean().optional(),
  recovery_stage: z.enum(["guided", "fresh", "familiar"] satisfies RecoveryStage[]).nullish(),
  guidance: help.nullish(),
}).refine(({ parameters: task, phase, split_retry, assistance, recovery_stage, guidance }) => {
  if ("layout" in task && task.layout === splitLayout) {
    return (phase === 2) === Boolean(split_retry) && !assistance && !recovery_stage && !guidance;
  }
  if (split_retry) return false;
  if (!guidance) return recovery_stage !== "guided";
  if (!matchesHelp(task, guidance)) return false;
  if (recovery_stage !== "guided") return assistance === guidance.kind;
  // The earlier writer kept a guided arithmetic anchor in progress even
  // after saving an example. Never accept that mismatch on ordinary work.
  if (guidance.kind === "hint") return !guidance.guide && (assistance === "hint" || assistance === "example");
  return assistance === "example";
});
const progress = z.discriminatedUnion("status", [
  z.object({ status: z.literal("started"), prompt, reward: z.null() }),
  z.object({ status: z.literal("completed"), prompt: z.null(), reward: reward.nullable() }),
  z.object({ status: z.literal("expired"), prompt: z.null(), reward: z.null() }),
]);
const verdict = z.object({
  attempt_id: z.uuid(),
  exercise_id: z.uuid(),
  ordinal: phase,
  verdict: z.enum(["correct", "incorrect"]),
  reveal_answer: z.union([numericResult, relation, neighbourPair, splitReveal]).nullable(),
  rule_version: z.string().optional(),
  progress,
}).refine(({ verdict, ordinal, reveal_answer }) =>
  (verdict === "incorrect" && ordinal === 2) === (reveal_answer !== null));

export type MissionProgress = z.infer<typeof progress>;
export type NumericVerdict = z.infer<typeof verdict> & { created: boolean };
export type NumericPrompt = z.infer<typeof prompt>;
export type NumericAnswer = string | SplitAnswer;

function missionPath(id: string) {
  return `/api/v1/kid/missions/${encodeURIComponent(id)}`;
}

export async function readNumericMission(id: string): Promise<MissionProgress> {
  return progress.parse(await request(`${missionPath(id)}/progress`));
}

export async function deferNumericTopic(id: string, exercise: string, key: string): Promise<MissionProgress> {
  const headers = { "X-Knowdom-Tablet": "1", "Idempotency-Key": key } satisfies Defer["parameters"]["header"];
  const saved = await request(`${missionPath(id)}/exercises/${encodeURIComponent(exercise)}/defer`, {
    method: "POST", headers,
  });
  return progress.parse(saved);
}

function matchesHelp(parameters: z.infer<typeof promptParameters>, { kind, facts, guide }: DailyHelp): boolean {
  if (!guide) return matchesFacts(parameters, kind, facts);
  if (facts.length !== 0 || (guide.example !== null) !== (kind === "example")) return false;
  if (guide.skill === "comparison") {
    if (parameters.kind !== "compare_natural") return false;
    if (!guide.example) return true;
    const [left, right] = guide.example;
    return !(left === parameters.left && right === parameters.right)
      && !(left === parameters.right && right === parameters.left);
  }
  if (guide.skill === "addition" || guide.skill === "subtraction") {
    if (parameters.kind !== undefined || parameters.operation !== guide.skill
      || parameters.layout !== "inline" || parameters.blank_position !== "result") return false;
    const [left, right] = parameters.operands;
    const answer = guide.skill === "addition"
      ? parameters.operands.reduce((total, operand) => total + operand, 0) : left - right;
    return Math.max(answer, left, right) <= 1000 && answer >= 0 && guide.example?.[2] !== answer;
  }
  if (parameters.kind !== "neighbouring_multiples" || parameters.step !== neighbourSteps[guide.skill]) return false;
  if (!guide.example) return true;
  const [lower, sample, upper] = guide.example;
  const { step, target } = parameters;
  // Hundreds and thousands guides frozen before tens could use a different
  // target within the same interval. Keep those existing rounds replayable.
  if (step !== 10) return sample !== target;
  return lower !== Math.floor((target - 1) / step) * step || upper !== (Math.floor(target / step) + 1) * step;
}

function matchesFacts(task: z.infer<typeof promptParameters>, kind: DailyHelp["kind"], facts: DailyHelp["facts"]) {
  if (task.kind !== undefined || task.layout !== "inline" || task.blank_position !== "result") return false;
  if (task.operation !== "multiplication" && task.operation !== "division") return false;
  const [left, right] = task.operands;
  const division = task.operation === "division";
  if (division && left % right !== 0) return false;
  const table = division ? right : Math.min(left, right);
  const groups = division ? left / right : Math.max(left, right);
  if (table <= 0 || facts.length !== (kind === "hint" ? 1 : 3)) return false;
  if (!facts.every(([factor, count, product]) => factor === table && count > 0 && product === factor * count)) return false;
  const [, anchor, product] = facts[0];
  if (anchor >= groups || (division && product === groups)) return false;
  if (kind === "hint") return true;
  return facts[1][1] === groups - anchor && facts[2][1] === groups;
}

export async function requestDailyHelp(id: string, exercise: NumericPrompt, kind: DailyHelp["kind"], key: string) {
  type Help = paths["/api/v1/kid/missions/{mission_id}/exercises/{exercise_id}/help"]["post"];
  const body: Help["requestBody"]["content"]["application/json"] = { kind };
  const result = help.extend({ progress }).parse(await request(
    `${missionPath(id)}/exercises/${encodeURIComponent(exercise.exercise_id)}/help`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Knowdom-Tablet": "1", "Idempotency-Key": key },
      body: JSON.stringify(body),
    },
  ));
  // Replay can include later progress. The help still belongs to the requested exercise.
  if (result.kind !== kind || !matchesHelp(exercise.parameters, result)) {
    throw new Error("Help does not match the request.");
  }
  return result;
}

export async function submitNumericAnswer(
  id: string, exercise: NumericPrompt, answer: NumericAnswer, key: string, activeMs?: number,
): Promise<NumericVerdict> {
  const task = exercise.parameters;
  const staged = "layout" in task && task.layout === splitLayout;
  if (staged) splitAnswer.parse(answer);
  else z.string().parse(answer);
  const body: Submit["requestBody"]["content"]["application/json"] = { answer, phase: exercise.phase };
  if (activeMs !== undefined && activeMs <= 86_400_000) body.active_ms = activeMs;
  const response = await requestResponse(
    `${missionPath(id)}/exercises/${encodeURIComponent(exercise.exercise_id)}/attempts`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Knowdom-Tablet": "1", "Idempotency-Key": key },
      body: JSON.stringify(body),
    },
  );
  const result = verdict.parse(await response.json());
  const created = response.status === 201;
  if (result.exercise_id !== exercise.exercise_id || result.ordinal !== exercise.phase) {
    throw new Error("Verdict does not match the submitted exercise and phase.");
  }
  if (staged) {
    if (result.rule_version !== "split-division.v1"
      || (result.reveal_answer !== null && !matchesSplitReveal(task, splitReveal.parse(result.reveal_answer)))) {
      throw new Error("Verdict does not match the split division contract.");
    }
    const next = result.progress.prompt;
    const firstFailure = exercise.phase === 1 && result.verdict === "incorrect";
    if ((firstFailure && created) || next?.exercise_id === exercise.exercise_id) {
      const saved = next?.split_retry;
      const nextTask = next?.parameters;
      if (!firstFailure || next?.exercise_id !== exercise.exercise_id || !saved || typeof answer === "string"
        || nextTask?.kind !== undefined || nextTask?.layout !== splitLayout
        || task.operands.some((operand, index) => operand !== nextTask.operands[index])
        || saved.left !== canonicalSplitNumber(answer.left) || saved.right !== canonicalSplitNumber(answer.right)
        || saved.total !== canonicalSplitNumber(answer.total)) {
        throw new Error("Saved retry does not match the submitted working.");
      }
    }
  } else {
    const reveal = task.kind === "compare_natural" ? relation
      : task.kind === "neighbouring_multiples" ? neighbourPair : numericResult;
    if (result.reveal_answer !== null) reveal.parse(result.reveal_answer);
  }
  return { ...result, created };
}

export async function reportNumericVerdict(id: string, attempt: string, body: ReportBody) {
  const result = await request(`${missionPath(id)}/attempts/${encodeURIComponent(attempt)}/dispute`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Knowdom-Tablet": "1" },
    body: JSON.stringify(body),
  });
  return z.object({ dispute_id: z.uuid() }).parse(result);
}
