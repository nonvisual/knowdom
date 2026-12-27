import { afterEach, expect, test, vi } from "vitest";

import { startPractice } from "./firstMission";

afterEach(() => vi.unstubAllGlobals());

test("retries an extra under the same key only for the same completed round", async () => {
  const first = crypto.randomUUID();
  const next = crypto.randomUUID();
  const storage = new Map<string, string>();
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  });
  const posts: { key: string | null; body: unknown }[] = [];
  vi.stubGlobal("fetch", (_path: string, init: RequestInit) => {
    posts.push({ key: new Headers(init.headers).get("Idempotency-Key"), body: JSON.parse(String(init.body)) });
    return Response.json(null, { status: 201 });
  });

  // Simulate an unusable reply, which keeps the request identity pending.
  await expect(startPractice("extra", first)).rejects.toThrow();
  await expect(startPractice("extra", first)).rejects.toThrow();
  await expect(startPractice("extra", next)).rejects.toThrow();
  await expect(startPractice("daily")).rejects.toThrow();

  expect(posts[0]).toMatchObject({ key: expect.any(String), body: { mission_type: "extra", after_mission_id: first } });
  expect(posts[1]).toEqual(posts[0]);
  expect(posts[2]?.body).toEqual({ mission_type: "extra", after_mission_id: next });
  expect(posts[2]?.key).not.toBe(posts[0]?.key);
  expect(posts[3]?.body).toEqual({ mission_type: "daily" });
});
