import { z } from "zod";

import type { paths } from "./generated";
import { request } from "./onboarding";

const sessionSchema = z.object({
  status: z.enum(["unpaired", "locked", "unlocked"]),
  kid_id: z.uuid().nullable(),
  expires_at: z.iso.datetime({ offset: true }).nullable(),
  session_id: z.uuid().nullish(),
});
const pairingCodeSchema = z.object({ code: z.string(), expires_at: z.iso.datetime({ offset: true }) });
const applied = z.object({ ok: z.literal(true) });
type Pin = paths["/api/v1/kid/unlock"]["post"]["requestBody"]["content"]["application/json"];
type Pairing = paths["/api/v1/kid/tablet"]["post"]["requestBody"]["content"]["application/json"];
export type KidSession = z.infer<typeof sessionSchema>;

const tabletHeaders = { "Content-Type": "application/json", "X-Knowdom-Tablet": "1" };

export async function setupPin(token: string, pin: Pin): Promise<void> {
  await request("/api/v1/parent/kid-pin", {
    method: "PUT",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(pin),
  });
}

export async function issuePairing(token: string): Promise<string> {
  const result = await request("/api/v1/parent/tablet-pairing", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  return pairingCodeSchema.parse(result).code;
}

export async function readKidSession(): Promise<KidSession> {
  return sessionSchema.parse(await request("/api/v1/kid/session"));
}

export async function recordKidActivity(sessionId: string): Promise<KidSession> {
  const body: paths["/api/v1/kid/activity"]["post"]["requestBody"]["content"]["application/json"] =
    { session_id: sessionId };
  return sessionSchema.parse(await request("/api/v1/kid/activity", {
    method: "POST", headers: tabletHeaders, body: JSON.stringify(body),
  }));
}

export async function pairTablet(pairing: Pairing): Promise<void> {
  await request("/api/v1/kid/tablet", {
    method: "POST", headers: tabletHeaders, body: JSON.stringify(pairing),
  });
}

export async function unlockKid(pin: Pin): Promise<void> {
  applied.parse(await request("/api/v1/kid/unlock", {
    method: "POST", headers: tabletHeaders, body: JSON.stringify(pin),
  }));
}

export async function lockKid(): Promise<void> {
  await request("/api/v1/kid/lock", { method: "POST", headers: tabletHeaders });
}
