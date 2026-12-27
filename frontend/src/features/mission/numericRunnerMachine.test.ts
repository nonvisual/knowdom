import { readFileSync } from "node:fs";

import fc from "fast-check";
import { expect, test, vi } from "vitest";
import { createActor, fromPromise, waitFor } from "xstate";

import type { MissionProgress, NumericPrompt, NumericVerdict } from "../../api/numericMission";
import { numericRunner } from "./numericRunnerMachine";

const chart = readFileSync(new URL("../../../../docs/04-statecharts.md", import.meta.url), "utf8")
  .split("## 2.")[0];
const edges = new Set([...chart.matchAll(/^\s*(\w+) --> (\w+)/gm)].map(([, from, to]) => `${from}:${to}`));
const prompt: NumericPrompt = {
  exercise_id: "exercise",
  remaining: 12,
  phase: 1,
  parameters: { layout: "column", operation: "addition", operands: [27, 38], blank_position: "result" },
};

const original: NumericPrompt = {
  exercise_id: "00000000-0000-4000-8000-000000000001", phase: 1, assistance: null,
  parameters: { layout: "inline", operation: "multiplication", operands: [4, 7], blank_position: "result" },
};
const started = (prompt: NumericPrompt): MissionProgress => ({ status: "started", reward: null, prompt });
const hint = { kind: "hint", facts: [[4, 5, 20]] };
const replacement = { ...prompt, exercise_id: "00000000-0000-4000-8000-000000000002" };
const expired = { status: "expired", prompt: null, reward: null } as const;
const topicKey = "00000000-0000-4000-8000-000000000003";

test("PBT-016 #223: only unanswered curriculum topics pause, without grading or carrying help", async () => {
  await fc.assert(fc.asyncProperty(
    fc.boolean(), fc.constantFrom<1 | 2>(1, 2), fc.boolean(), fc.boolean(), fc.boolean(),
    async (daily, phase, withHint, lost, stop) => {
      const current = { ...original, phase, remaining: 2 };
      const result = stop ? expired : started({ ...replacement, remaining: 2 });
      const request = vi.fn().mockResolvedValueOnce(Response.json(started(current)));
      if (withHint) request.mockResolvedValueOnce(Response.json({
        ...hint, progress: started({ ...current, assistance: "hint" }),
      }));
      if (lost) request.mockRejectedValueOnce(new TypeError("Lost response"));
      request.mockResolvedValueOnce(Response.json(result));
      vi.stubGlobal("fetch", request);
      const returnHome = vi.fn();
      const showResult = vi.fn();
      const actor = createActor(numericRunner.provide({ actions: { returnHome, showResult } }), {
        input: { missionId: "mission", daily },
      }).start();
      try {
        const entry = phase === 1 ? "ExercisePrompt" : "RetryWithHint";
        await waitFor(actor, (state) => state.matches(entry));
        if (withHint && daily) {
          actor.send({ type: "HELP", kind: "hint", key: "help" });
          await waitFor(actor, (state) => state.matches(entry));
          expect(actor.getSnapshot().context.support).toEqual(hint);
        }
        const callsBefore = request.mock.calls.length;
        actor.send({ type: "DEFER", key: topicKey });
        if (!daily || phase !== 1) {
          expect(request).toHaveBeenCalledTimes(callsBefore);
          expect(actor.getSnapshot().value).toBe(entry);
          return;
        }
        expect(actor.getSnapshot().value).toBe("DeferPending");
        expect(edges.has(`${entry}:DeferPending`)).toBe(true);
        actor.send({ type: "SUBMIT", answer: "0", key: "ignored" });
        actor.send({ type: "DEFER", key: "ignored" });
        if (lost) {
          await waitFor(actor, (state) => state.matches("DeferFailed"));
          expect(edges.has("DeferPending:DeferFailed")).toBe(true);
          actor.send({ type: "RETRY_REQUEST" });
          expect(actor.getSnapshot().value).toBe("DeferPending");
          expect(edges.has("DeferFailed:DeferPending")).toBe(true);
        }
        const next = stop ? "KingdomHome" : "ExercisePrompt";
        const restored = await waitFor(actor, (state) => state.matches(next));
        expect(edges.has(`DeferPending:${next}`)).toBe(true);
        const expected = [
          `/api/v1/kid/missions/mission/exercises/${original.exercise_id}/defer`,
          { method: "POST", cache: "no-store", headers: { "X-Knowdom-Tablet": "1", "Idempotency-Key": topicKey } },
        ];
        expect(request.mock.calls.slice(callsBefore)).toEqual(lost ? [expected, expected] : [expected]);
        expect(restored.context).toMatchObject({ progress: result, topicDeferred: true });
        for (const field of ["deferKey", "pending", "support", "verdict"] as const) {
          expect(restored.context[field]).toBeUndefined();
        }
        expect(showResult).not.toHaveBeenCalled();
        expect(returnHome).toHaveBeenCalledTimes(Number(stop));
      } finally {
        actor.stop();
        vi.unstubAllGlobals();
      }
    },
  ), { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 100 });
});

test.each(["lost/reload", "stale", "locked"])("#223: reconcile defer after %s", async (scenario) => {
  const saved = started(replacement);
  const request = vi.fn().mockResolvedValueOnce(Response.json(started(original)));
  if (scenario === "lost/reload") request.mockRejectedValueOnce(new TypeError("Lost response"));
  else request.mockResolvedValueOnce(Response.json({}, { status: scenario === "stale" ? 409 : 401 }));
  request.mockResolvedValueOnce(Response.json(saved));
  vi.stubGlobal("fetch", request);
  const actor = createActor(numericRunner, { input: { missionId: "mission", daily: true } }).start();
  try {
    await waitFor(actor, (state) => state.matches("ExercisePrompt"));
    actor.send({ type: "DEFER", key: topicKey });
    if (scenario === "lost/reload") {
      await waitFor(actor, (state) => state.matches("DeferFailed"));
      actor.send({ type: "RELOAD" });
    }
    const restored = await waitFor(actor, (state) => state.matches(scenario === "locked" ? "Locked" : "ExercisePrompt"));
    expect(restored.context.deferKey).toBeUndefined();
    expect(restored.context.topicDeferred).toBeUndefined();
    if (scenario === "locked") {
      expect(restored.context.progress).toBeUndefined();
      expect(request).toHaveBeenCalledTimes(2);
    } else {
      expect(restored.context.progress).toEqual(saved);
      expect(request.mock.calls[2]?.[0]).toBe("/api/v1/kid/missions/mission/progress");
    }
  } finally {
    actor.stop();
    vi.unstubAllGlobals();
  }
});

test.each([
  { scenario: "same prompt", progress: started({ ...original, assistance: "hint" }),
    state: "ExercisePrompt", support: hint },
  { scenario: "superseded by an example", progress: started({ ...original, assistance: "example" }),
    state: "ExercisePrompt", support: undefined },
  { scenario: "another exercise with its own hint", progress: started({
    ...original, exercise_id: "00000000-0000-4000-8000-000000000002", assistance: "hint",
    parameters: { layout: "inline", operation: "multiplication", operands: [6, 8], blank_position: "result" },
  }), state: "ExercisePrompt", support: undefined },
  { scenario: "completed", progress: { status: "completed", prompt: null, reward: { amount: 5, balance_after: 105 } },
    state: "MissionComplete", support: undefined },
  { scenario: "expired", progress: { status: "expired", prompt: null, reward: null },
    state: "Unavailable", support: undefined },
])("F-012 lost help response: restore authoritative progress on replay ($scenario)", async ({
  progress, state, support,
}) => {
  const http = vi.fn().mockResolvedValueOnce(Response.json(started(original)))
    .mockRejectedValueOnce(new TypeError("Lost response"))
    .mockResolvedValueOnce(Response.json({ ...hint, progress }));
  vi.stubGlobal("fetch", http);
  const actor = createActor(numericRunner, { input: { missionId: "daily", daily: true } }).start();
  try {
    await waitFor(actor, (snapshot) => snapshot.matches("ExercisePrompt"));
    actor.send({ type: "HELP", kind: "hint", key: "one" });
    await waitFor(actor, (snapshot) => snapshot.matches("HelpFailed"));
    actor.send({ type: "RETRY_REQUEST" });
    const restored = await waitFor(actor, (snapshot) => !snapshot.matches("HelpPending"));
    expect(http).toHaveBeenCalledTimes(3);
    expect(http.mock.calls[2]).toEqual(http.mock.calls[1]);
    expect(restored.value).toBe(state);
    expect(restored.context.progress).toEqual(progress);
    expect(restored.context.support).toEqual(support);
    expect(restored.context.helpRequest).toBeUndefined();
  } finally {
    actor.stop();
    vi.unstubAllGlobals();
  }
});

test("PBT-016 F-012: checked help preserves the phase and retries the same request without submitting", async () => {
  await fc.assert(fc.asyncProperty(
    fc.constantFrom<1 | 2>(1, 2), fc.boolean(), fc.boolean(),
    async (phase, lost, restoredExample) => {
      const progress: MissionProgress = {
        status: "started", reward: null,
        prompt: { ...prompt, phase, assistance: restoredExample ? "example" : null,
          parameters: { layout: "inline", operation: "multiplication", operands: [4, 7], blank_position: "result" } },
      };
      const keys: string[] = [];
      const kind = restoredExample ? "example" : "hint";
      const machine = numericRunner.provide({
        actors: {
          load: fromPromise(async (): Promise<MissionProgress> => progress),
          help: fromPromise(async ({ input }) => {
            keys.push(input.helpRequest?.key ?? "");
            if (lost && keys.length === 1) throw new Error("Lost response");
            const facts: [number, number, number][] = [[4, 5, 20]];
            if (restoredExample) facts.push([4, 2, 8], [4, 7, 28]);
            return { kind, facts, progress: started({ ...progress.prompt, assistance: kind }) };
          }),
        },
      });
      const actor = createActor(machine, { input: { missionId: "daily", daily: true } }).start();
      try {
        const entry = phase === 1 ? "ExercisePrompt" : "RetryWithHint";
        await waitFor(actor, (state) => state.matches(entry));
        actor.send({ type: "HELP", kind: restoredExample ? "hint" : "example", key: "ignored" });
        expect(actor.getSnapshot().value).toBe(entry);
        actor.send({ type: "HELP", kind, key: "one" });
        expect(actor.getSnapshot().value).toBe("HelpPending");
        actor.send({ type: "SUBMIT", answer: "0", key: "ignored" });
        actor.send({ type: "HELP", kind, key: "ignored" });
        if (lost) {
          await waitFor(actor, (state) => state.matches("HelpFailed"));
          actor.send({ type: "RETRY_REQUEST" });
        }
        await waitFor(actor, (state) => state.matches(entry));
        expect(keys).toEqual(lost ? ["one", "one"] : ["one"]);
        const { context } = actor.getSnapshot();
        expect(context.progress).toEqual(started({ ...progress.prompt, assistance: kind }));
        expect(context.support?.kind).toBe(kind);
        expect(context.verdict).toBeUndefined();
        expect(context.pending).toBeUndefined();
        actor.send({ type: "PAUSE" });
        expect(actor.getSnapshot().value).toBe("KingdomHome");
      } finally {
        actor.stop();
      }
    },
  ), { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 100 });
});

test("PBT-016 F-013: numeric feedback, retry, reveal and completion follow the mission chart", async () => {
  await fc.assert(fc.asyncProperty(
    fc.constantFrom<1 | 2>(1, 2),
    fc.boolean(),
    fc.boolean(),
    fc.boolean(),
    fc.array(fc.constantFrom("CONTINUE", "RELOAD", "RETRY_REQUEST", "PRACTISE_AGAIN")),
    async (startingPhase, correct, finalExercise, created, earlyEvents) => {
      const current = { ...prompt, phase: startingPhase };
      const started = (exercise: NumericPrompt): MissionProgress => ({
        status: "started", prompt: exercise, reward: null,
      });
      const firstFailure = !correct && startingPhase === 1;
      const progress: MissionProgress = firstFailure
        ? started({ ...current, phase: 2 })
        : finalExercise
          ? { status: "completed", prompt: null, reward: { amount: 5, balance_after: 105, material: "review" } }
          : started({ ...prompt, exercise_id: "next-exercise" });
      const submitted: NumericVerdict = {
        attempt_id: "attempt",
        exercise_id: current.exercise_id,
        ordinal: startingPhase,
        verdict: correct ? "correct" : "incorrect",
        reveal_answer: !correct && startingPhase === 2 ? "65" : null,
        progress,
        created,
      };
      let resultSignals = 0;
      const machine = numericRunner.provide({
        actions: { showResult: () => { resultSignals++; } },
        actors: {
          load: fromPromise(async () => started(current)),
          submit: fromPromise(async () => submitted),
        },
      });
      const actor = createActor(machine, { input: { missionId: "mission" } });
      const visited: string[] = [];
      actor.subscribe(({ value }) => {
        const state = String(value);
        if (visited.at(-1) !== state) visited.push(state);
      });
      actor.start();
      try {
        const entry = startingPhase === 1 ? "ExercisePrompt" : "RetryWithHint";
        const feedback = correct ? "VerdictCorrect" : firstFailure ? "VerdictIncorrect" : "Reveal";
        const animate = !firstFailure && finalExercise && created;
        const next = firstFailure ? "RetryWithHint" : finalExercise ? "MissionComplete" : "ExercisePrompt";

        await waitFor(actor, (state) => state.matches(entry));
        for (const type of earlyEvents) actor.send({ type });
        actor.send({ type: "SUBMIT", answer: " ", key: "ignored" });
        expect(actor.getSnapshot().value).toBe(entry);
        actor.send({ type: "SUBMIT", answer: correct ? "65" : "0", key: "request" });
        await waitFor(actor, (state) => state.matches(feedback));
        expect(actor.getSnapshot().context.verdict).toEqual(submitted);
        expect(resultSignals).toBe(0);
        actor.send({ type: "CONTINUE" });
        expect(visited).toEqual(["MissionBriefing", entry, "VerdictPending", feedback, animate ? "RewardMoment" : next]);
        expect(resultSignals).toBe(Number(progress.status === "completed"));

        // Practice and MissionComplete can be traversed without a separate screen.
        const path = ["MissionBriefing", ...(startingPhase === 1 ? ["Practice"] : []),
          entry, "VerdictPending", feedback, next, ...(animate ? ["RewardMoment"] : [])];
        for (let index = 1; index < path.length; index++) {
          expect(edges.has(`${path[index - 1]}:${path[index]}`)).toBe(true);
        }
      } finally {
        actor.stop();
      }
    },
  ), { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 100 });
});

test("PBT-016 F-012: practising again returns to the kingdom for a choice", async () => {
  await fc.assert(fc.asyncProperty(
    fc.integer({ min: 0, max: 15 }), fc.boolean(),
    async (amount, created) => {
      let returned = 0;
      const progress: MissionProgress = {
        status: "completed", prompt: null, reward: { amount, balance_after: 140, material: "review" },
      };
      const machine = numericRunner.provide({
        actions: { returnHome: () => { returned++; } },
        actors: {
          load: fromPromise(async (): Promise<MissionProgress> => ({ status: "started", reward: null, prompt })),
          submit: fromPromise(async (): Promise<NumericVerdict> => ({
            attempt_id: "final", exercise_id: prompt.exercise_id, ordinal: 1, verdict: "correct",
            reveal_answer: null, progress, created,
          })),
        },
      });
      const actor = createActor(machine, { input: { missionId: "mission" } }).start();
      try {
        await waitFor(actor, (state) => state.matches("ExercisePrompt"));
        actor.send({ type: "PRACTISE_AGAIN" });
        expect(returned).toBe(0);
        actor.send({ type: "SUBMIT", answer: "65", key: "request" });
        await waitFor(actor, (state) => state.matches("VerdictCorrect"));
        actor.send({ type: "CONTINUE" });
        const completion = amount > 0 && created ? "RewardMoment" : "MissionComplete";
        expect(actor.getSnapshot().value).toBe(completion);
        actor.send({ type: "PRACTISE_AGAIN" });
        expect(actor.getSnapshot().value).toBe("KingdomHome");
        expect(edges.has(`${completion}:KingdomHome`)).toBe(true);
        expect(returned).toBe(1);
      } finally {
        actor.stop();
      }
    },
  ), { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 100 });
});
