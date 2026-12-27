import { afterEach, expect, test, vi } from "vitest";

import { missionSize, readKidHome, startPractice } from "./firstMission";

afterEach(() => vi.unstubAllGlobals());

test.each([
  { curriculum: true, status: "expired", count: 0, accepted: true },
  { curriculum: true, status: "expired", count: 1, accepted: true },
  { curriculum: true, status: "expired", count: 12, accepted: true },
  { curriculum: true, status: "expired", count: 13, accepted: false },
  { curriculum: true, status: "started", count: 1, accepted: false },
  { curriculum: true, status: "started", count: 12, accepted: true },
  { curriculum: true, status: "completed", count: 1, accepted: false },
  { curriculum: false, status: "expired", count: 1, accepted: false },
])("only an expired curriculum plan may be shorter ($curriculum $status $count)", async ({
  curriculum, status, count, accepted,
}) => {
  const ids = Array.from({ length: count }, () => crypto.randomUUID());
  const mission = {
    mission_id: crypto.randomUUID(),
    source_receipt_id: curriculum ? null : crypto.randomUUID(),
    practice_date: "2026-12-27",
    sequence: 1,
    status,
    blocks: [
      { topic_id: "A3", exercise_ids: ids.slice(0, 12) },
      { topic_id: "A2", exercise_ids: ids.slice(12) },
    ].filter(({ exercise_ids }) => exercise_ids.length > 0),
  };
  vi.stubGlobal("fetch", (path: string) => Response.json(path.endsWith("/treasury")
    ? { balance: 100 } : { status, mission, available_mission_types: [] }));
  const home = readKidHome(new AbortController().signal);
  if (!accepted) {
    await expect(home).rejects.toThrow();
    return;
  }
  const saved = (await home).mission;
  expect(saved).toEqual(mission);
  expect(saved && missionSize(saved)).toBe(count);
});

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
