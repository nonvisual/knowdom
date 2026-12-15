import { z } from "zod";

import type { paths } from "./generated";
import { request } from "./onboarding";

type Start = paths["/api/v1/kid/missions"]["post"];
const mission = z.object({
  mission_id: z.uuid(),
  source_receipt_id: z.uuid(),
  practice_date: z.iso.date(),
  sequence: z.int().positive(),
  status: z.enum(["started", "completed", "expired"]),
  blocks: z.array(z.object({
    topic_id: z.enum(["A2", "A3", "A4", "A5", "A6"]), exercise_ids: z.array(z.uuid()).min(1).max(12),
  })).min(1).max(5).refine((blocks) => {
    const ids = blocks.flatMap((block) => block.exercise_ids);
    return ids.length === 12 && new Set(ids).size === 12
      && new Set(blocks.map((block) => block.topic_id)).size === blocks.length;
  }),
});
const practice = z.object({
  status: z.enum(["waiting_for_confirmation", "ready", "started", "completed", "expired"]),
  mission: mission.nullable(),
});
const treasury = z.object({ balance: z.int().nonnegative() });

export async function readKidHome(signal: AbortSignal) {
  const [view, funds] = await Promise.all([
    request("/api/v1/kid/practice", { signal }).then((value) => practice.parse(value)),
    request("/api/v1/kid/treasury", { signal }).then((value) => treasury.parse(value)),
  ]);
  return { ...view, balance: funds.balance };
}

const pendingStart = "knowdom.pendingPracticeStart";

export function clearPendingStart() {
  sessionStorage.removeItem(pendingStart);
}

export async function startPractice() {
  const key = sessionStorage.getItem(pendingStart) ?? crypto.randomUUID();
  sessionStorage.setItem(pendingStart, key);
  const headers = { "X-Knowdom-Tablet": "1", "Idempotency-Key": key } satisfies Start["parameters"]["header"];
  const result = mission.parse(await request("/api/v1/kid/missions", {
    method: "POST",
    headers,
  }));
  if (sessionStorage.getItem(pendingStart) === key) clearPendingStart();
  return result;
}
