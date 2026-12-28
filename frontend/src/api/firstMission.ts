import { z } from "zod";

import type { paths } from "./generated";
import { request } from "./onboarding";

type Start = paths["/api/v1/kid/missions"]["post"];
type StartBody = Start["requestBody"]["content"]["application/json"];
export type MissionType = StartBody["mission_type"];
const missionType = z.enum(["daily", "voluntary", "extra", "fresh", "reinforcement"] satisfies MissionType[]);
const topic = z.enum(["A2", "A3", "A4", "A5", "A6", "A9"]);
const mission = z.object({
  mission_id: z.uuid(),
  source_receipt_id: z.uuid().nullable(),
  practice_date: z.iso.date(),
  sequence: z.int().positive(),
  status: z.enum(["started", "completed", "expired"]),
  blocks: z.array(z.object({
    topic_id: topic, exercise_ids: z.array(z.uuid()).min(1).max(18),
  })).max(topic.options.length),
}).refine(({ blocks, source_receipt_id, status }) => {
  const ids = blocks.flatMap((block) => block.exercise_ids);
  const validCount = source_receipt_id !== null ? ids.length === 12
    : status === "expired" ? ids.length <= 18 : [6, 12, 18].includes(ids.length);
  return validCount
    && new Set(ids).size === ids.length && new Set(blocks.map((block) => block.topic_id)).size === blocks.length;
});
export type PracticeMission = z.infer<typeof mission>;

export function missionSize({ blocks }: PracticeMission) {
  return blocks.reduce((total, block) => total + block.exercise_ids.length, 0);
}
const practice = z.object({
  daily_completed: z.boolean().optional(),
  practice_date: z.iso.date().optional(),
  estimated_minutes: z.int().min(1).max(15).nullish(),
  remaining_exercises: z.int().min(1).max(18).nullish(),
  status: z.enum(["waiting_for_confirmation", "ready", "started", "completed", "expired"]),
  mission: mission.nullable(),
  available_mission_types: z.array(missionType),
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

const pending = z.object({
  key: z.uuid(), type: missionType, afterMissionId: z.uuid().optional(), practiceDate: z.iso.date().optional(),
});

function readPending(): unknown {
  try {
    return JSON.parse(sessionStorage.getItem(pendingStart) ?? "null");
  } catch {
    return null;
  }
}

export async function startPractice(type: MissionType, afterMissionId?: string, date?: string) {
  const saved = pending.safeParse(readPending());
  const predecessor = type === "extra" ? afterMissionId : undefined;
  const practiceDate = type === "daily" || type === "voluntary" ? date : undefined;
  const key = saved.success && saved.data.type === type && saved.data.afterMissionId === predecessor
    && saved.data.practiceDate === practiceDate
    ? saved.data.key : crypto.randomUUID();
  const entry = JSON.stringify({ key, type, afterMissionId: predecessor, practiceDate });
  sessionStorage.setItem(pendingStart, entry);
  const headers = { "X-Knowdom-Tablet": "1", "Idempotency-Key": key } satisfies Start["parameters"]["header"];
  const body: StartBody = { mission_type: type, after_mission_id: predecessor, practice_date: practiceDate };
  const result = mission.parse(await request("/api/v1/kid/missions", {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }));
  if (sessionStorage.getItem(pendingStart) === entry) clearPendingStart();
  return result;
}
