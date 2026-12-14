import { z } from "zod";

import type { paths } from "./generated";

const route = "/api/v1/parent/onboarding";
type Onboarding = paths[typeof route]["get"]["responses"][200]["content"]["application/json"];
type Submission = paths[typeof route]["post"]["requestBody"]["content"]["application/json"];
type Login = paths["/api/v1/auth/login"]["post"]["requestBody"]["content"]["application/json"];

export const kingdomNames = ["amber-castle", "cloudwood", "silver-grove"] as const;
const completed = z.strictObject({
  status: z.literal("photo_prompt"),
  kid_id: z.uuid(),
  kingdom_name: z.enum(kingdomNames),
  consent_version: z.literal(1),
  consent_granted_at: z.iso.datetime({ offset: true }),
});
const onboardingSchema = z.discriminatedUnion("status", [
  z.strictObject({ status: z.literal("pending") }),
  completed,
]);

export class RequestError extends Error {
  constructor(readonly status: number, readonly code?: string) {
    super(`Request failed: HTTP ${status}`);
  }
}

export async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await requestResponse(path, init);
  if (response.status === 204) return undefined;
  return response.json();
}

export async function requestResponse(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(path, { ...init, cache: "no-store" });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => undefined);
    const error = z.object({ code: z.string() }).safeParse(body);
    throw new RequestError(response.status, error.success ? error.data.code : undefined);
  }
  return response;
}

export async function signIn(login: Login): Promise<string> {
  const body = await request("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(login),
  });
  return z.object({ access_token: z.string() }).parse(body).access_token;
}

export async function readOnboarding(token: string): Promise<z.infer<typeof onboardingSchema>> {
  const result = onboardingSchema.parse(await request(route, {
    headers: { Authorization: `Bearer ${token}` },
  }));
  return result satisfies Onboarding;
}

export async function completeOnboarding(
  token: string, submission: Submission, requestKey: string,
): Promise<z.infer<typeof completed>> {
  return completed.parse(await request(route, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      "Idempotency-Key": requestKey,
    },
    body: JSON.stringify(submission),
  }));
}
