import { readFileSync } from "node:fs";

import fc from "fast-check";
import { expect, test } from "vitest";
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
