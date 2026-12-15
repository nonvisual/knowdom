import { readFileSync } from "node:fs";

import fc from "fast-check";
import { expect, test } from "vitest";
import { createActor, fromPromise, waitFor, type ActorRefFrom } from "xstate";

import type { startPractice } from "../../api/firstMission";
import type { MissionProgress, NumericPrompt, NumericVerdict } from "../../api/numericMission";
import { numericRunner } from "./numericRunnerMachine";

const chart = readFileSync(new URL("../../../../docs/04-statecharts.md", import.meta.url), "utf8")
  .split("## 2.")[0];
const edges = new Set([...chart.matchAll(/^\s*(\w+) --> (\w+)/gm)].map(([, from, to]) => `${from}:${to}`));
const prompt: NumericPrompt = {
  exercise_id: "exercise",
  remaining: 12,
  phase: 1,
  parameters: { layout: "column", operation: "addition", operands: [27, 38] },
};

async function practiseAgain(
  actor: ActorRefFrom<typeof numericRunner>, visited: string[], failStart: boolean, progress: MissionProgress,
) {
  const beforeStart = visited.length - 1;
  actor.send({ type: "PRACTISE_AGAIN" });
  actor.send({ type: "PRACTISE_AGAIN" });
  if (failStart) {
    await waitFor(actor, (state) => state.matches("StartFailed"));
    expect(actor.getSnapshot().context.progress).toEqual(progress);
    actor.send({ type: "PRACTISE_AGAIN" });
  }
  await waitFor(actor, (state) => state.matches("ExercisePrompt"));
  expect(actor.getSnapshot().context.missionId).toBe("repeat");
  expect(actor.getSnapshot().context.progress?.prompt?.exercise_id).toBe("repeat-exercise");
  const repeatPath = visited.slice(beforeStart);
  expect(repeatPath.slice(-2)).toEqual(["MissionBriefing", "ExercisePrompt"]);
  for (let index = 1; index < repeatPath.length - 1; index++) {
    expect(edges.has(`${repeatPath[index - 1]}:${repeatPath[index]}`)).toBe(true);
  }
}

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
      const machine = numericRunner.provide({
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
        actor.send({ type: "CONTINUE" });
        expect(visited).toEqual(["MissionBriefing", entry, "VerdictPending", feedback, animate ? "RewardMoment" : next]);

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

test("PBT-016 F-012: completion can start another mission, including at the coin cap", async () => {
  await fc.assert(fc.asyncProperty(
    fc.integer({ min: 0, max: 15 }), fc.boolean(), fc.boolean(),
    async (amount, created, failStart) => {
      const progress: MissionProgress = {
        status: "completed", prompt: null, reward: { amount, balance_after: 140, material: "review" },
      };
      let startCalls = 0;
      const machine = numericRunner.provide({
        actors: {
          load: fromPromise(async ({ input }) => ({
            status: "started", reward: null,
            prompt: { ...prompt, exercise_id: input === "mission" ? prompt.exercise_id : "repeat-exercise" },
          })),
          submit: fromPromise(async (): Promise<NumericVerdict> => ({
            attempt_id: "final", exercise_id: prompt.exercise_id, ordinal: 1, verdict: "correct",
            reveal_answer: null, progress, created,
          })),
          start: fromPromise(async (): ReturnType<typeof startPractice> => {
            if (++startCalls === 1 && failStart) throw new Error("Offline");
            return {
              mission_id: "repeat", source_receipt_id: "receipt", practice_date: "2026-12-15",
              sequence: 2, status: "started", blocks: [],
            };
          }),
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
        await waitFor(actor, (state) => state.matches("ExercisePrompt"));
        actor.send({ type: "PRACTISE_AGAIN" });
        expect(startCalls).toBe(0);
        actor.send({ type: "SUBMIT", answer: "65", key: "request" });
        await waitFor(actor, (state) => state.matches("VerdictCorrect"));
        actor.send({ type: "CONTINUE" });
        expect(actor.getSnapshot().value).toBe(amount > 0 && created ? "RewardMoment" : "MissionComplete");
        await practiseAgain(actor, visited, failStart, progress);
        expect(startCalls).toBe(failStart ? 2 : 1);
      } finally {
        actor.stop();
      }
    },
  ), { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 100 });
});

test.each(["completed", "expired"] as const)("F-012: %s repeat replay hands off once without loading it", async (status) => {
  const loads: string[] = [];
  let startCalls = 0;
  let homeReturns = 0;
  const machine = numericRunner.provide({
    actions: { returnHome: () => { homeReturns++; } },
    actors: {
      load: fromPromise(async ({ input }): Promise<MissionProgress> => {
        loads.push(input);
        return { status: "completed", prompt: null, reward: null };
      }),
      start: fromPromise(async (): ReturnType<typeof startPractice> => {
        if (++startCalls === 1) throw new Error("Lost response");
        return {
          mission_id: "closed-repeat", source_receipt_id: "receipt", practice_date: "2026-12-15",
          sequence: 2, status, blocks: [],
        };
      }),
    },
  });
  const actor = createActor(machine, { input: { missionId: "mission" } }).start();
  try {
    await waitFor(actor, (state) => state.matches("MissionComplete"));
    actor.send({ type: "PRACTISE_AGAIN" });
    await waitFor(actor, (state) => state.matches("StartFailed"));
    actor.send({ type: "PRACTISE_AGAIN" });
    actor.send({ type: "PRACTISE_AGAIN" });
    const restored = await waitFor(actor, (state) => state.matches("KingdomHome"));
    expect(restored.status).toBe("done");
    expect(edges.has("StartingPractice:KingdomHome")).toBe(true);
    expect({ loads, startCalls, homeReturns }).toEqual({ loads: ["mission"], startCalls: 2, homeReturns: 1 });
  } finally {
    actor.stop();
  }
});
