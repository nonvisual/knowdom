import { z } from "zod";

import { numericResult, operands, operation } from "./arithmetic";
import type { paths } from "./generated";
import { request } from "./onboarding";

type DocumentRoute = paths["/api/v1/documents/{document_id}"]["get"];
type ConfirmRoute = paths["/api/v1/documents/{document_id}/confirm"]["post"];
type ResultRoute = paths["/api/v1/documents/{document_id}/result"]["get"];

const mark = z.enum(["correct", "incorrect", "unmarked", "uncertain"]);
const draft = z.object({
  coverage: z.enum(["complete", "incomplete"]),
  items: z.array(z.object({
    operation, operands, ordinal: z.int().min(1).max(64),
    observed_answer: numericResult.nullable(),
    observed_mark: mark,
    topic_id: z.string().nullable(),
    legibility: z.enum(["clear", "uncertain"]),
  })).max(64),
});
const receipt = z.object({
  kid_id: z.uuid(),
  receipt_id: z.uuid(),
  next_practice_date: z.iso.date(),
  confirmed_items: z.array(z.object({
    operation, operands, answer: z.string(), observed_mark: z.enum(["correct", "incorrect", "unmarked"]),
  })),
});
const worksheet = z.object({
  document_id: z.uuid(),
  status: z.enum(["pending", "awaiting_review", "confirmed", "discarded"]),
  photo_status: z.string(),
  elapsed_seconds: z.int().nonnegative(),
  estimated_seconds: z.int().positive(),
  draft_revision: z.int().positive().nullable(),
  draft: draft.nullable(),
  usable: z.array(z.int()),
  conflicts: z.array(z.int()),
  receipt: receipt.nullable(),
});
const practiceResult = z.discriminatedUnion("status", [
  z.object({ status: z.literal("pending") }),
  z.object({
    status: z.literal("completed"),
    correct_exercise_count: z.int().min(0).max(12),
    committed_reward_summary: z.object({ mission_completion_amount: z.int().nonnegative() }),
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

export async function discardWorksheet(token: string, id: string, key: string): Promise<void> {
  await request(`${documentPath(id)}/discard`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": key },
  });
}
