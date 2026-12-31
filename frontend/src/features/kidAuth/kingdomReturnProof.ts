import { randomUUID } from "node:crypto";
import type { Page, Request } from "@playwright/test";

import type { Kingdom, KingdomCommand } from "../../api/kingdom";
import type { DailyHelp, MissionProgress } from "../../api/numericMission";
import { expect } from "../../shared/browserProof";
import { practiceHome } from "../../shared/practiceSlotsProof";
import { kingdomSnapshot } from "./kingdomProof";

export const lessonDay = "2026-12-15";
export const returnDay = "2026-12-22";

const operands = [[247, 386], [12, 14], [21, 17], [30, 25], [42, 16], [25, 30]];
const reward = { amount: 10, balance_after: 25 };
const hint: DailyHelp = { kind: "hint", facts: [], guide: { skill: "addition", example: null } };
const example: DailyHelp = { kind: "example", facts: [], guide: { skill: "addition", example: [287, 138, 425] } };

// Inheritance (100) plus a first side on two days (5 each), less tower (60) and nest (30).
const previousSites: Kingdom["owned"] = ["tower", "nest"];
const lessonReplies = [
  { exercise: 0, ordinal: 1, verdict: "incorrect", reveal_answer: null },
  { exercise: 0, ordinal: 2, verdict: "incorrect", reveal_answer: "633" },
  ...operands.slice(1).map((_, i) => ({
    exercise: i + 1, ordinal: 1, verdict: "correct", reveal_answer: null,
  } as const)),
] as const;
const kingdomChanges: Partial<Record<string, Partial<Pick<Kingdom, "balance" | "goal" | "owned">>>> = {
  "buy:flowers": { balance: 15, owned: [...previousSites, "flowers"] },
  "goal:garden": { goal: "garden" },
  "buy:garden": { balance: 5, owned: [...previousSites, "flowers", "garden"], goal: null },
  "goal:banner": { goal: "banner" },
};

function checkMutation(request: Request, keys: string[], goalChange: boolean) {
  expect(request.method()).toBe("POST");
  expect(request.headers()["x-knowdom-tablet"]).toBe("1");
  if (goalChange) return;
  const key = request.headers()["idempotency-key"]!;
  expect(key).toMatch(/^[a-f\d-]{36}$/);
  expect(keys).not.toContain(key);
  keys.push(key);
}

// Keep the fictional snapshots across page loads; none of these writes reach a ledger.
export async function routeKingdomReturn(page: Page) {
  const kid = randomUUID();
  const kingdom = { ...kingdomSnapshot(20, 2), introduced: true, owned: previousSites };
  const exerciseIds = operands.map(() => randomUUID());
  const mission = {
    mission_id: randomUUID(), source_receipt_id: null, practice_date: lessonDay, sequence: 1,
    blocks: [{ topic_id: "A4", exercise_ids: exerciseIds }],
  };
  const missionPath = `/missions/${mission.mission_id}`;
  const exercisePath = (index: number) => `${missionPath}/exercises/${exerciseIds[index]}`;
  const writes: unknown[] = [];
  const mutationKeys: string[] = [];
  let day = lessonDay;
  let started = false;
  let support: DailyHelp | null = null;
  let nextReply = 0;
  const completed = () => nextReply === lessonReplies.length;
  function progress(): MissionProgress {
    const next = lessonReplies[nextReply];
    if (!next) return { status: "completed", prompt: null, reward };
    const { exercise, ordinal } = next;
    return { status: "started", reward: null, prompt: {
      exercise_id: exerciseIds[exercise]!, remaining: exerciseIds.length - exercise, phase: ordinal,
      parameters: { layout: "inline", operation: "addition", operands: operands[exercise]!, blank_position: "result" },
      ...(exercise === 0 && support ? { assistance: support.kind, guidance: support } : {}),
    } };
  }

  function read(path: string) {
    switch (path) {
      case "/session": return {
        status: "unlocked", kid_id: kid, expires_at: new Date(Date.now() + 300_000).toISOString(),
      };
      case "/practice/home": {
        const status = day === returnDay || !started ? "ready" : completed() ? "completed" : "started";
        return practiceHome({
          day, mainStatus: status, adventures: ["mixed"],
          main: status === "ready" ? null : { ...mission, status },
        });
      }
      case "/treasury": return { balance: kingdom.balance };
      case "/kingdom": return kingdom;
      case `${missionPath}/progress`: return progress();
      default: throw new Error(`Unexpected #263 browser request: GET ${path}`);
    }
  }

  function write(path: string, request: Request) {
    const body = request.postDataJSON();
    checkMutation(request, mutationKeys, path === "/kingdom" && body?.action === "goal");
    if (path === "/kingdom") {
      const { action, value }: KingdomCommand = body;
      const change = kingdomChanges[`${action}:${value}`];
      if (!change) throw new Error(`Unexpected kingdom command: ${action}:${value}`);
      writes.push({ path, body });
      return { json: Object.assign(kingdom, change) };
    }
    if (path === "/missions/main") {
      writes.push({ path, body });
      expect(started).toBe(false);
      started = true;
      return { status: 201, json: { ...mission, status: "started" } };
    }
    if (path === `${exercisePath(0)}/help`) {
      writes.push({ path: "help", exercise: 0, body });
      expect(body.kind).toBe(support ? "example" : "hint");
      support = body.kind === "example" ? example : hint;
      return { json: { ...support, progress: progress() } };
    }
    const next = lessonReplies[nextReply];
    if (!next || path !== `${exercisePath(next.exercise)}/attempts`) {
      throw new Error(`Unexpected #263 browser request: ${request.method()} ${path}`);
    }
    const { exercise, ...verdict } = next;
    writes.push({ path: "attempts", exercise, answer: body.answer, phase: body.phase });
    nextReply++;
    if (completed()) {
      Object.assign(kingdom, { balance: reward.balance_after, lessons: 3 });
    }
    return { status: 201, json: {
      ...verdict, attempt_id: randomUUID(), exercise_id: exerciseIds[exercise], progress: progress(),
    } };
  }

  await page.route("**/api/v1/kid/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api\/v1\/kid/, "");
    return route.fulfill(request.method() === "GET" ? { json: read(path) } : write(path, request));
  });
  return { writes, returnAfterWeek: () => { day = returnDay; } };
}
