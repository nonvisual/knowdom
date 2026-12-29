import { afterEach, expect, test, vi } from "vitest";

import { missionSize, readKidHome, startPractice, type MissionStart } from "./firstMission";

afterEach(() => vi.unstubAllGlobals());

test.each([
  { curriculum: true, status: "expired", count: 0, accepted: true },
  { curriculum: true, status: "expired", count: 1, accepted: true },
  { curriculum: true, status: "expired", count: 12, accepted: true },
  { curriculum: true, status: "expired", count: 18, accepted: true },
  { curriculum: true, status: "expired", count: 19, accepted: false },
  { curriculum: true, status: "started", count: 1, accepted: false },
  { curriculum: true, status: "started", count: 6, accepted: true },
  { curriculum: true, status: "started", count: 12, accepted: true },
  { curriculum: true, status: "started", count: 18, accepted: true },
  { curriculum: true, status: "started", count: 13, accepted: false },
  { curriculum: true, status: "completed", count: 1, accepted: false },
  { curriculum: false, status: "expired", count: 1, accepted: false },
  { curriculum: false, status: "started", count: 18, accepted: false },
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
      { topic_id: "A3", exercise_ids: ids.slice(0, 18) },
      { topic_id: "A2", exercise_ids: ids.slice(18) },
    ].filter(({ exercise_ids }) => exercise_ids.length > 0),
  };
  const view = {
    practice_date: mission.practice_date,
    main: { status: "day_off", mission: null, estimated_minutes: null, remaining_exercises: null },
    side: {
      mission, lesson_kind: curriculum ? "side" : "worksheet", mode: null, minutes: null, skill: null,
      estimated_minutes: null, remaining_exercises: null, latest_mission_id: mission.mission_id,
      available_skills: [], retry_skills: [], worksheet_mission_types: [], default_minutes: 5,
      lengths: [
        { minutes: 5, exercise_count: 6, base_coins: 5 },
        { minutes: 10, exercise_count: 12, base_coins: 5 },
      ],
    },
  };
  vi.stubGlobal("fetch", (path: string) => Response.json(path.endsWith("/treasury")
    ? { balance: 100 } : view));
  const home = readKidHome(new AbortController().signal);
  if (!accepted) {
    await expect(home).rejects.toThrow();
    return;
  }
  const saved = (await home).side.mission;
  expect(saved).toEqual(mission);
  expect(saved && missionSize(saved)).toBe(count);
});

test("a lost reply reuses the key only for the same choice, predecessor and day", async () => {
  const first = crypto.randomUUID();
  const next = crypto.randomUUID();
  const storage = new Map<string, string>();
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  });
  const posts: { path: string; key: string | null; body: unknown }[] = [];
  vi.stubGlobal("fetch", (path: string, init: RequestInit) => {
    posts.push({ path, key: new Headers(init.headers).get("Idempotency-Key"), body: JSON.parse(String(init.body)) });
    return Response.json(null, { status: 201 });
  });

  // Simulate an unusable reply, which keeps the request identity pending.
  const day = "2026-12-27";
  const side = (latest_side_mission_id: string, selection: Extract<MissionStart, { slot: "side" }>["body"]["selection"],
    practice_date = day): MissionStart => ({ slot: "side", body: { practice_date, latest_side_mission_id, selection } });
  const main = (practice_date: string): MissionStart => ({ slot: "main", body: { practice_date } });
  const topic = { mode: "topic", skill: "addition", minutes: 5 } as const;
  const requests = [
    side(first, topic), main(day), side(first, { skill: topic.skill, minutes: 5, mode: "topic" }), main(day),
    side(next, topic), side(next, { ...topic, minutes: 10 }), side(next, { ...topic, skill: "division" }),
    side(next, { mode: "retry", minutes: 5 }), side(next, { mode: "retry", minutes: 5 }, "2026-12-28"),
    main("2026-12-28"), side(next, { mode: "worksheet", mission_type: "fresh" }, "2026-12-28"),
    side(next, { mode: "worksheet", mission_type: "reinforcement" }, "2026-12-28"),
  ];
  for (const command of requests) await expect(startPractice(command)).rejects.toThrow();
  for (const [index, command] of requests.entries()) {
    expect(posts[index]).toMatchObject({
      path: `/api/v1/kid/missions/${command.slot}`, key: expect.any(String), body: command.body,
    });
  }
  expect(posts[2]).toEqual(posts[0]);
  expect(posts[3]).toEqual(posts[1]);
  expect(new Set(posts.map(({ key }) => key)).size).toBe(requests.length - 2);
});
