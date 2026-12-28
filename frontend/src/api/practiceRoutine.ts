import { practiceRoutineSchema, type PracticeRoutine } from "../shared/practiceRoutine";
import type { paths } from "./generated";
import { request } from "./onboarding";

type Route = paths["/api/v1/kids/{kid_id}/practice-routine"];
type KidId = Route["get"]["parameters"]["path"]["kid_id"];
type RoutineResponse = Route["get"]["responses"][200]["content"]["application/json"];
type RoutineBody = Route["put"]["requestBody"]["content"]["application/json"];

function routinePath(kidId: KidId) {
  return `/api/v1/kids/${encodeURIComponent(kidId)}/practice-routine`;
}

export async function readPracticeRoutine(token: string, kidId: KidId, signal: AbortSignal) {
  const result = practiceRoutineSchema.parse(await request(routinePath(kidId), {
    headers: { Authorization: `Bearer ${token}` }, signal,
  }));
  return result satisfies RoutineResponse;
}

export async function writePracticeRoutine(token: string, kidId: KidId, routine: PracticeRoutine) {
  const body: RoutineBody = routine;
  const result = practiceRoutineSchema.parse(await request(routinePath(kidId), {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }));
  return result satisfies RoutineResponse;
}
