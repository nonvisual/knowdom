import { afterEach, expect, test, vi } from "vitest";

import { fixtureValley } from "../shared/fixtures/valley";
import { changeValley, clearPendingValley, keepPendingValleyFor, readPendingValley, type PendingAction } from "./valley";

const pending: PendingAction = {
  scope: "first-session",
  key: crypto.randomUUID(),
  command: { action: "search", target: "fox", choice: "", expected_cycle: 3 },
};

function install(fetch: typeof globalThis.fetch) {
  const saved = new Map<string, string>();
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => saved.get(key) ?? null,
    setItem: (key: string, value: string) => saved.set(key, value),
    removeItem: (key: string) => saved.delete(key),
  });
  vi.stubGlobal("fetch", fetch);
}

afterEach(() => vi.unstubAllGlobals());

test("retries an unreadable POST with the same key and payload, including the server cycle", async () => {
  const saved = { ...fixtureValley(7, 3), trip: { target: "fox", keepsake: null, due_turn: 4 } };
  const fetch = vi.fn<typeof globalThis.fetch>()
    .mockResolvedValueOnce(Response.json(null)).mockResolvedValueOnce(Response.json(saved));
  install(fetch);
  const signal = new AbortController().signal;
  await expect(changeValley(pending, signal)).rejects.toThrow();
  const retry = readPendingValley(pending.scope)!;
  expect(retry).toEqual(pending);
  expect(readPendingValley("second-session")).toBeUndefined();
  await expect(changeValley(retry, signal)).resolves.toEqual(saved);
  expect(fetch.mock.calls).toEqual(Array(2).fill(["/api/v1/kid/kingdom/valley", {
    method: "POST", cache: "no-store", signal, body: JSON.stringify(pending.command),
    headers: {
      "Content-Type": "application/json", "X-Knowdom-Tablet": "1", "Idempotency-Key": pending.key,
    },
  }]));
  expect(readPendingValley(pending.scope)).toBeUndefined();
});

test.each([[409, "stale_cycle"], [401, "unauthorized"]])("does not keep a rejected HTTP %s action", async (status, code) => {
  const fetch = vi.fn<typeof globalThis.fetch>().mockResolvedValue(Response.json({ code }, { status }));
  install(fetch);
  await expect(changeValley(pending, new AbortController().signal)).rejects.toMatchObject({ status, code });
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(readPendingValley(pending.scope)).toBeUndefined();
});

test("a late old reply cannot clear the new session's retry or return an old balance", async () => {
  let release!: (response: Response) => void;
  const delayed = new Promise<Response>((resolve) => { release = resolve; });
  install(vi.fn<typeof globalThis.fetch>().mockReturnValueOnce(delayed).mockResolvedValueOnce(Response.json(null)));
  const first = new AbortController();
  const request = changeValley(pending, first.signal);
  const checked = expect(request).rejects.toMatchObject({ name: "AbortError" });
  first.abort();
  clearPendingValley();
  const second = { ...pending, scope: "second-session", key: crypto.randomUUID() };
  await expect(changeValley(second, new AbortController().signal)).rejects.toThrow();
  release(Response.json(fixtureValley(70)));
  await checked;
  expect(readPendingValley(second.scope)).toEqual(second);
  keepPendingValleyFor("third-session");
  expect(readPendingValley(second.scope)).toBeUndefined();
});
