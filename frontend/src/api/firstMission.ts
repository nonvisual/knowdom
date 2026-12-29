import { z } from "zod";

import { practiceSkills } from "../shared/practiceSkills";
import type { paths } from "./generated";
import { request } from "./onboarding";

const homePath = "/api/v1/kid/practice/home";
const mainPath = "/api/v1/kid/missions/main";
const sidePath = "/api/v1/kid/missions/side";
type HomeResponse = paths[typeof homePath]["get"]["responses"][200]["content"]["application/json"];
type MainStart = paths[typeof mainPath]["post"];
type SideStart = paths[typeof sidePath]["post"];
type StartBody<T extends MainStart | SideStart> = T["requestBody"]["content"]["application/json"];
type SideBody = StartBody<SideStart>;
// The server accepts old topic requests only to replay them; this client never sends one.
export type StartSelection = Exclude<SideBody["selection"], { mode: "topic" }>;
export type MissionStart =
  | { slot: "main"; body: StartBody<MainStart> }
  | { slot: "side"; body: Omit<SideBody, "selection"> & { selection: StartSelection } };
export type MissionSlot = MissionStart["slot"];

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
const slot = {
  mission: mission.nullable(),
  estimated_minutes: z.int().min(1).max(15).nullable(),
  remaining_exercises: z.int().min(1).max(18).nullable(),
};
const minutes = z.union([z.literal(5), z.literal(10)]);
const skill = z.enum(practiceSkills);
const side = z.object({
  ...slot,
  lesson_kind: z.enum(["worksheet", "daily", "voluntary", "extra", "side"]).nullable(),
  mode: z.enum(["mixed", "topic", "retry"]).nullable(),
  minutes: minutes.nullable(),
  skill: skill.nullable(),
  latest_mission_id: z.uuid().nullable(),
  generated_modes: z.array(z.enum(["mixed", "familiar", "retry"])).max(3),
  worksheet_mission_types: z.array(z.enum(["fresh", "reinforcement"])),
  lengths: z.array(z.object({
    minutes, exercise_count: z.int().positive(), base_coins: z.int().nonnegative(),
  })).length(2),
  default_minutes: minutes,
}).refine((value) => value.latest_mission_id === (value.mission?.mission_id ?? null)
  && new Set(value.lengths.map((length) => length.minutes)).size === 2);
const practice = z.object({
  practice_date: z.iso.date(),
  main: z.object({ ...slot, status: z.enum(["ready", "started", "completed", "stopped", "day_off", "unavailable"]) }),
  side,
}).refine(({ practice_date, main, side }) => {
  const expectedMainStatus = { ready: null, started: "started", completed: "completed", stopped: "expired",
    day_off: null, unavailable: null }[main.status];
  return (main.mission?.status ?? null) === expectedMainStatus
    && [main.mission, side.mission].every((saved) => !saved || saved.practice_date === practice_date);
});
const treasury = z.object({ balance: z.int().nonnegative() });

export async function readKidHome(signal: AbortSignal) {
  const [view, funds] = await Promise.all([
    request(homePath, { signal }).then((value) => practice.parse(value) satisfies HomeResponse),
    request("/api/v1/kid/treasury", { signal }).then((value) => treasury.parse(value)),
  ]);
  return { ...view, balance: funds.balance };
}

export type KidPracticeHome = Awaited<ReturnType<typeof readKidHome>>;
const pendingStart = "knowdom.pendingPracticeStart";

function storageKey(slot: MissionSlot) {
  return `${pendingStart}.${slot}`;
}

export function clearPendingStart(slot?: MissionSlot) {
  if (slot) sessionStorage.removeItem(storageKey(slot));
  else {
    sessionStorage.removeItem(storageKey("main"));
    sessionStorage.removeItem(storageKey("side"));
    sessionStorage.removeItem(pendingStart);
  }
}

const pending = z.object({ key: z.uuid(), binding: z.string() });

function readPending(storage: string): unknown {
  try {
    return JSON.parse(sessionStorage.getItem(storage) ?? "null");
  } catch {
    return null;
  }
}

function startBinding(command: MissionStart) {
  if (command.slot === "main") return command.body.practice_date;
  const { practice_date, latest_side_mission_id, selection } = command.body;
  if (selection.mode === "worksheet") return JSON.stringify([practice_date, latest_side_mission_id,
    selection.mode, selection.mission_type]);
  return JSON.stringify([practice_date, latest_side_mission_id, selection.mode, selection.minutes ?? 5, null]);
}

export async function startPractice(command: MissionStart) {
  const { slot, body } = command;
  const storage = storageKey(slot);
  const binding = startBinding(command);
  const saved = pending.safeParse(readPending(storage));
  const key = saved.success && saved.data.binding === binding ? saved.data.key : crypto.randomUUID();
  const entry = JSON.stringify({ key, binding });
  sessionStorage.setItem(storage, entry);
  const headers = { "X-Knowdom-Tablet": "1", "Idempotency-Key": key } satisfies
    MainStart["parameters"]["header"] & SideStart["parameters"]["header"];
  const result = mission.parse(await request(slot === "main" ? mainPath : sidePath, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }));
  if (sessionStorage.getItem(storage) === entry) clearPendingStart(slot);
  return result;
}
