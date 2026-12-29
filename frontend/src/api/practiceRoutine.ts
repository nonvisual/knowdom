import { practicePlanSchema, recommendationSchema, type PlanConfirmation } from "../shared/practiceRoutine";
import type { paths } from "./generated";
import { request } from "./onboarding";

type Route = paths["/api/v1/kids/{kid_id}/practice-plan"];
type KidId = Route["get"]["parameters"]["path"]["kid_id"];
type PlanResponse = Route["get"]["responses"][200]["content"]["application/json"];
type ConfirmBody = Route["put"]["requestBody"]["content"]["application/json"];
type SetupResponse = paths["/api/v1/parent/practice-plan"]["get"]["responses"][200]["content"]["application/json"];

function practicePlanPath(kidId: KidId) {
  return `/api/v1/kids/${encodeURIComponent(kidId)}/practice-plan`;
}

export async function readPracticePlan(token: string, kidId: KidId, signal: AbortSignal, limit?: number) {
  const search = limit === undefined ? "" : `?limit_minutes=${limit}`;
  const result = practicePlanSchema.parse(await request(`${practicePlanPath(kidId)}${search}`, {
    headers: { Authorization: `Bearer ${token}` }, signal,
  }));
  return result satisfies PlanResponse;
}

export async function previewStartingPlan(token: string, limit: number, signal: AbortSignal) {
  const result = recommendationSchema.parse(await request(`/api/v1/parent/practice-plan?limit_minutes=${limit}`, {
    headers: { Authorization: `Bearer ${token}` }, signal,
  }));
  return result satisfies SetupResponse;
}

export async function confirmPracticePlan(token: string, kidId: KidId, plan: PlanConfirmation) {
  const body: ConfirmBody = plan;
  const result = practicePlanSchema.parse(await request(practicePlanPath(kidId), {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }));
  return result satisfies PlanResponse;
}
