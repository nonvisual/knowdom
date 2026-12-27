import { z } from "zod";

import { blankPosition, numericResult, operands, operation } from "./arithmetic";
import { comparisonPrompt, relation } from "./comparison";
import type { components, paths } from "./generated";
import { neighbourPair, neighbourTask } from "./neighbours";
import { request, requestResponse } from "./onboarding";

type Submit = paths["/api/v1/kid/missions/{mission_id}/exercises/{exercise_id}/attempts"]["post"];
type Defer = paths["/api/v1/kid/missions/{mission_id}/exercises/{exercise_id}/defer"]["post"];
type Report = paths["/api/v1/kid/missions/{mission_id}/attempts/{attempt_id}/dispute"]["post"];
type ReportBody = Report["requestBody"]["content"]["application/json"];
export const reportReason = z.enum(["answer", "wording", "rule"] satisfies ReportBody["reason"][]);
const phase = z.union([z.literal(1), z.literal(2)]);
type Material = NonNullable<components["schemas"]["CommittedReward"]["material"]>;
const reward = z.object({
  amount: z.int().nonnegative(), balance_after: z.int().nonnegative(),
  material: z.enum(["new", "mixed", "review"] satisfies Material[]).nullish(),
});
const factor = z.int().min(0).max(99999);
const whole = z.int().min(0).max(10_000);
const order = z.union([z.literal(-1), z.literal(0), z.literal(1)]);
const comparisonExample = z.tuple([whole, whole, order])
  .refine(([left, right, sign]) => Math.sign(left - right) === sign);
function neighbourGuide<S extends "hundreds" | "thousands">(skill: S, step: 100 | 1000) {
  return z.strictObject({
    skill: z.literal(skill),
    example: z.tuple([whole, z.int().min(1).max(9999), whole])
      .refine(([lower, target, upper]) => lower % step === 0 && upper % step === 0
        && lower < target && target <= lower + step && upper > target && target >= upper - step)
      .nullable(),
  });
}
const checkedGuide = z.discriminatedUnion("skill", [
  z.strictObject({ skill: z.literal("comparison"), example: comparisonExample.nullable() }),
  neighbourGuide("hundreds", 100), neighbourGuide("thousands", 1000),
]);
export type DailyGuide = z.infer<typeof checkedGuide>;
const help = z.object({
  kind: z.enum(["hint", "example"]),
  facts: z.array(z.tuple([factor, factor, z.int().nonnegative()])).max(3),
  guide: checkedGuide.nullish(),
});
export type DailyHelp = z.infer<typeof help>;
const prompt = z.object({
  assistance: help.shape.kind.nullish(),
  exercise_id: z.uuid(),
  remaining: z.int().min(1).max(12).optional(),
  phase,
  parameters: z.union([
    comparisonPrompt,
    neighbourTask,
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
  ]),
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
  reveal_answer: z.union([numericResult, relation, neighbourPair]).nullable(),
  progress,
}).refine(({ verdict, ordinal, reveal_answer }) =>
  (verdict === "incorrect" && ordinal === 2) === (reveal_answer !== null));

export type MissionProgress = z.infer<typeof progress>;
export type NumericVerdict = z.infer<typeof verdict> & { created: boolean };
export type NumericPrompt = z.infer<typeof prompt>;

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

function matchesHelp(parameters: NumericPrompt["parameters"], { kind, facts, guide }: DailyHelp): boolean {
  if (!guide) {
    return parameters.kind === undefined && facts.length === (kind === "hint" ? 1 : 3);
  }
  if (facts.length !== 0 || (guide.example !== null) !== (kind === "example")) return false;
  if (guide.skill === "comparison") {
    if (parameters.kind !== "compare_natural") return false;
    if (!guide.example) return true;
    const [left, right] = guide.example;
    return !(left === parameters.left && right === parameters.right)
      && !(left === parameters.right && right === parameters.left);
  }
  return parameters.kind === "neighbouring_multiples"
    && parameters.step === (guide.skill === "hundreds" ? 100 : 1000)
    && guide.example?.[1] !== parameters.target;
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
  id: string, exercise: NumericPrompt, answer: string, key: string, activeMs?: number,
): Promise<NumericVerdict> {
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
  if (result.exercise_id !== exercise.exercise_id || result.ordinal !== exercise.phase) {
    throw new Error("Verdict does not match the submitted exercise and phase.");
  }
  const reveal = exercise.parameters.kind === "compare_natural" ? relation
    : exercise.parameters.kind === "neighbouring_multiples" ? neighbourPair : numericResult;
  if (result.reveal_answer !== null) reveal.parse(result.reveal_answer);
  return { ...result, created: response.status === 201 };
}

export async function reportNumericVerdict(id: string, attempt: string, body: ReportBody) {
  const result = await request(`${missionPath(id)}/attempts/${encodeURIComponent(attempt)}/dispute`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Knowdom-Tablet": "1" },
    body: JSON.stringify(body),
  });
  return z.object({ dispute_id: z.uuid() }).parse(result);
}
