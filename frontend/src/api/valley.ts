import { z } from "zod";

import { commandSchema, snapshot, type Valley } from "../shared/valleySchema";
import type { components } from "./generated";
import { request, RequestError } from "./onboarding";

export type { Color, Command, Finish, Forecast, Offer, Pet, PetName, Toy, Valley, ValleySite } from "../shared/valleySchema";

const path = "/api/v1/kid/kingdom/valley";
const storage = "knowdom.pendingValley";
const pendingSchema = z.object({ scope: z.string(), key: z.uuid(), command: commandSchema });
export type PendingAction = z.infer<typeof pendingSchema>;

function parsePending() {
  try {
    return pendingSchema.safeParse(JSON.parse(sessionStorage.getItem(storage) ?? "null")).data;
  } catch {
    return undefined;
  }
}

export function readPendingValley(scope: string) {
  const pending = parsePending();
  return pending?.scope === scope ? pending : undefined;
}

export function keepPendingValleyFor(scope?: string) {
  if (!scope || !readPendingValley(scope)) clearPendingValley();
}

export function clearPendingValley(action?: PendingAction) {
  try {
    if (!action || parsePending()?.key === action.key) sessionStorage.removeItem(storage);
  } catch {
    // Browser policy can disallow storage. Do not prevent login or logout.
  }
}

export async function readValley(signal: AbortSignal): Promise<Valley> {
  return snapshot.parse(await request(path, { signal })) satisfies components["schemas"]["ValleySnapshot"];
}

export function definitiveValleyError(error: unknown) {
  return error instanceof RequestError && error.status >= 400 && error.status < 500
    && error.status !== 408 && error.status !== 429;
}

export async function changeValley(action: PendingAction, signal: AbortSignal): Promise<Valley> {
  signal.throwIfAborted();
  sessionStorage.setItem(storage, JSON.stringify(action));
  try {
    const updated = snapshot.parse(await request(path, {
      method: "POST", signal, body: JSON.stringify(action.command satisfies components["schemas"]["ValleyCommand"]),
      headers: { "Content-Type": "application/json", "X-Knowdom-Tablet": "1", "Idempotency-Key": action.key },
    }));
    signal.throwIfAborted();
    clearPendingValley(action);
    return updated;
  } catch (error) {
    if (!signal.aborted && definitiveValleyError(error)) clearPendingValley(action);
    throw error;
  }
}
