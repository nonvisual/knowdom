import { z } from "zod";

import type { components, paths } from "./generated";
import { request } from "./onboarding";

type FocusRoute = paths["/api/v1/kids/{kid_id}/practice-focus"];
type ConfirmFocus = components["schemas"]["ConfirmPracticeFocus"];
type FocusResponse = FocusRoute["get"]["responses"][200]["content"]["application/json"];
type FocusBody = FocusRoute["put"]["requestBody"]["content"]["application/json"];
type KidId = FocusRoute["get"]["parameters"]["path"]["kid_id"];

export const practiceTopic = z.enum(["multiplication", "division"] satisfies ConfirmFocus["topics"]);
export type PracticeTopic = z.infer<typeof practiceTopic>;
const selection = z.strictObject({
  document_id: z.uuid(), draft_revision: z.int().positive(),
  topics: z.tuple([practiceTopic], practiceTopic),
});
export type FocusSelection = z.infer<typeof selection>;
const focus = z.object({ topics: z.array(practiceTopic) }) satisfies z.ZodType<FocusResponse>;

function focusPath(kidId: KidId) {
  return `/api/v1/kids/${encodeURIComponent(kidId)}/practice-focus`;
}

export async function readPracticeFocus(token: string, kidId: KidId, signal?: AbortSignal) {
  return focus.parse(await request(focusPath(kidId), {
    headers: { Authorization: `Bearer ${token}` }, signal,
  }));
}

export async function writePracticeFocus(token: string, kidId: KidId, value: FocusSelection | null) {
  const body: FocusBody = value === null ? {} : selection.parse(value);
  return focus.parse(await request(focusPath(kidId), {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }));
}
