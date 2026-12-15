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
  parameters: { layout: "column", operation: "addition", operands: [27, 38] },
};

test("PBT-016 F-013: numeric feedback, retry, reveal and completion follow the mission chart", async () => {
  await fc.assert(fc.asyncProperty(
    fc.constantFrom<1 | 2>(1, 2),
    fc.boolean(),
    fc.boolean(),
    fc.boolean(),
    fc.array(fc.constantFrom("CONTINUE", "RELOAD", "RETRY_REQUEST")),
    async (startingPhase, correct, finalExercise, created, earlyEvents) => {
      const current = { ...prompt, phase: startingPhase };
      const started = (exercise: NumericPrompt): MissionProgress => ({
        status: "started", prompt: exercise, reward: null,
      });
      const firstFailure = !correct && startingPhase === 1;
      const progress: MissionProgress = firstFailure
        ? started({ ...current, phase: 2 })
        : finalExercise
          ? { status: "completed", prompt: null, reward: { amount: 5, balance_after: 105 } }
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
