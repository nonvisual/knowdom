import { z } from "zod";

import type { paths } from "./generated";

type Health = paths["/health"]["get"]["responses"][200]["content"]["application/json"];
const healthSchema = z.strictObject({ status: z.literal("ok") });

export async function readHealth(baseUrl: URL, transport: typeof fetch = fetch): Promise<Health> {
  const response = await transport(new URL("/health", baseUrl));
  if (!response.ok) {
    throw new Error(`Health request failed: HTTP ${response.status}`);
  }
  const body: unknown = await response.json();
  return healthSchema.parse(body);
}
