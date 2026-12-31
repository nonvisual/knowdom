import { z } from "zod";

import { blankPosition, numericResult, operands, operation } from "./arithmetic";
import { comparison, relation } from "./comparison";
import type { paths } from "./generated";
import { worksheetNeighbourStep, worksheetNeighbourTask, observedNumber, observedPair } from "./neighbours";
import { request, requestResponse } from "./onboarding";
import { completedSplitDivision, worksheetQuotient } from "./parentSplitDivision";
import { practiceTopic } from "./practiceFocus";
import { splitLayout, splitParameters } from "./splitDivision";

type DocumentRoute = paths["/api/v1/documents/{document_id}"]["get"];
type RetryRoute = paths["/api/v1/documents/{document_id}/retry"]["post"];
type ConfirmRoute = paths["/api/v1/documents/{document_id}/confirm"]["post"];
type ResultRoute = paths["/api/v1/documents/{document_id}/result"]["get"];

const mark = z.enum(["correct", "incorrect", "unmarked", "uncertain"]);
const ordinal = z.int().min(1).max(64);
const signStatus = z.enum(["visible", "blank", "ambiguous", "unreadable"]);
const row = z.union([
  z.object({
    kind: z.undefined().optional(), operation, operands, ordinal, blank_position: blankPosition,
    observed_answer: numericResult.nullable(), observed_mark: mark,
    topic_id: z.string().nullable(), legibility: z.enum(["clear", "uncertain"]),
  }),
  z.object({
    kind: z.literal("compare_natural"), ordinal, left: z.int().min(0).max(99999),
    right: z.int().min(0).max(99999), observed_sign: relation.nullable(),
    sign_status: signStatus, observed_mark: mark, topic_id: z.literal("A9").nullable(),
  }).refine((item) => (item.observed_sign !== null) === (item.sign_status === "visible")),
  z.object({
    kind: z.literal("neighbouring_multiples"), ordinal, target: observedNumber,
    step: worksheetNeighbourStep.nullable(), observed_left: observedNumber.nullable(),
    observed_right: observedNumber.nullable(), observed_mark: mark, topic_id: z.literal("A9").nullable(),
  }).refine(({ topic_id, step, target }) => topic_id === null || (step !== null && target >= 1 && target < 10_000)),
  z.object({
    kind: z.literal(splitLayout), ordinal, dividend: observedNumber, divisor: observedNumber,
    left_part: observedNumber, right_part: observedNumber,
    observed_left: worksheetQuotient.nullable(), observed_right: worksheetQuotient.nullable(),
    observed_total: worksheetQuotient.nullable(), observed_mark: mark, topic_id: z.literal("A3"),
  }),
  z.object({
    kind: z.literal("excluded"), ordinal, reason: z.enum(["unsupported_layout", "unmapped_item"]),
  }),
]);
const draft = z.object({
  schema_version: z.enum(["vision-extraction.v1", "vision-extraction.v2", "vision-extraction.v3"]),
  coverage: z.enum(["complete", "incomplete"]),
  issues: z.array(z.enum(["missing_item", "illegible_item", "uncertain_mark", "unmapped_item", "unsupported_layout"])),
  items: z.array(row).max(64),
});
const receipt = z.object({
  kid_id: z.uuid(),
  receipt_id: z.uuid(),
  next_practice_date: z.iso.date(),
  confirmed_items: z.array(z.union([
    z.object({ draft: comparison, answer: relation, observed_mark: mark }),
    z.object({ draft: worksheetNeighbourTask, answer: observedPair, observed_mark: mark }),
    z.object({
      kind: z.literal(splitLayout), draft: splitParameters,
      answer: z.string().regex(/^[0-9]{1,6}\|[0-9]{1,6}\|[0-9]{1,6}$/), observed_mark: mark,
    }),
    z.object({ draft: z.undefined().optional(), operation, operands, answer: numericResult,
      blank_position: blankPosition, observed_mark: mark }),
  ])),
});
const worksheet = z.object({
  document_id: z.uuid(),
  status: z.enum(["pending", "awaiting_review", "confirmed", "discarded"]),
  photo_status: z.string(),
  elapsed_seconds: z.int().nonnegative(),
  estimated_seconds: z.int().positive(),
  draft_revision: z.int().positive().nullable(),
  draft: draft.nullable(),
  coverage_allows_confirmation: z.boolean(),
  usable: z.array(z.int()),
  conflicts: z.array(z.int()),
  topics: z.array(practiceTopic),
  arithmetic_checks: z.array(z.object({
    ordinal, expected_answer: z.int().min(0).max(99999), verdict: z.enum(["correct", "incorrect"]),
  })).default([]),
  receipt: receipt.nullable(),
});
const practiceResult = z.discriminatedUnion("status", [
  z.object({ status: z.literal("pending") }),
  z.object({
    status: z.literal("completed"),
    correct_exercise_count: z.int().min(0).max(12),
    committed_reward_summary: z.object({ mission_completion_amount: z.int().nonnegative() }),
    split_division: completedSplitDivision.optional(),
  }),
]);

export type Worksheet = z.infer<typeof worksheet>;
export type Receipt = z.infer<typeof receipt>;

function documentPath(id: DocumentRoute["parameters"]["path"]["document_id"]) {
  return `/api/v1/documents/${encodeURIComponent(id)}`;
}

export async function readWorksheet(token: string, id: string): Promise<Worksheet> {
  return worksheet.parse(await request(documentPath(id), {
    headers: { Authorization: `Bearer ${token}` },
  }));
}

export async function readPracticeResult(
  token: string, id: ResultRoute["parameters"]["path"]["document_id"],
) {
  return practiceResult.parse(await request(`${documentPath(id)}/result`, {
    headers: { Authorization: `Bearer ${token}` },
  }));
}

export async function confirmWorksheet(
  token: string, id: string, key: string, revision: number, excluded: number[],
): Promise<Receipt> {
  const body: ConfirmRoute["requestBody"]["content"]["application/json"] = { draft_revision: revision, excluded };
  return receipt.parse(await request(`${documentPath(id)}/confirm`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`, "Idempotency-Key": key, "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  }));
}

export async function retryWorksheet(token: string, id: RetryRoute["parameters"]["path"]["document_id"]) {
  await requestResponse(`${documentPath(id)}/retry`, {
    method: "POST", headers: { Authorization: `Bearer ${token}` },
  });
}

export async function discardWorksheet(token: string, id: string, key: string): Promise<void> {
  await request(`${documentPath(id)}/discard`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": key },
  });
}
