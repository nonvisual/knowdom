import { readFileSync } from "node:fs";

import fc from "fast-check";
import { expect, test, vi } from "vitest";
import { createActor, fromPromise, waitFor } from "xstate";

import { requestDailyHelp, type DailyGuide, type DailyHelp, type MissionProgress, type NumericPrompt, type NumericVerdict } from "../../api/numericMission";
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
const gradeFour = { profile: "DE-BB-grade4.v1", topic_id: "A9", version: 1 } as const;
const numberSkills: [NumericPrompt["parameters"], DailyGuide][] = [
  [{ ...gradeFour, kind: "compare_natural", left: 86, right: 68,
    interaction: { kind: "single_choice", choices: ["<", "=", ">"] } },
  { skill: "comparison", example: [42, 47, -1] }],
  [{ ...gradeFour, kind: "neighbouring_multiples", target: 100, step: 100 },
    { skill: "hundreds", example: [100, 200, 300] }],
  // A pre-0025 guide could choose another target with the same neighbours.
  [{ ...gradeFour, kind: "neighbouring_multiples", target: 2251, step: 1000 },
    { skill: "thousands", example: [2000, 2250, 3000] }],
  [{ ...gradeFour, kind: "neighbouring_multiples", target: 30, step: 10 },
    { skill: "tens", example: [10, 20, 30] }],
  [{ layout: "inline", operation: "addition", operands: [37, 25], blank_position: "result" },
    { skill: "addition", example: [46, 27, 73] }],
  [{ layout: "inline", operation: "subtraction", operands: [325, 128], blank_position: "result" },
    { skill: "subtraction", example: [64, 28, 36] }],
];
const replacement = { ...prompt, exercise_id: "00000000-0000-4000-8000-000000000002" };
const expired = { status: "expired", prompt: null, reward: null } as const;
const topicKey = "00000000-0000-4000-8000-000000000003";

test("PBT-016 #248: restore only the saved recovery guidance", async () => {
  await fc.assert(fc.asyncProperty(fc.boolean(), fc.boolean(), fc.boolean(), async (lost, reload, success) => {
    const first = { ...original, phase: 2 as const, remaining: 3 };
    const task = { layout: "inline", operation: "multiplication", blank_position: "result" } as const;
    const guide: NumericPrompt = { exercise_id: replacement.exercise_id, phase: 1, remaining: 2,
      parameters: { ...task, operands: [4, 6] }, recovery_stage: "guided", assistance: "hint",
      guidance: { kind: "hint", facts: [[4, 5, 20]] } };
    const next: NumericPrompt = { exercise_id: topicKey, phase: 1, remaining: 1,
      parameters: { ...task, operands: [3, 6] }, recovery_stage: success ? "fresh" : "familiar" };
    const response = (before: NumericPrompt, after: NumericPrompt, correct: boolean, status = 201, reveal: string | null = null) =>
      Response.json({ attempt_id: topicKey, exercise_id: before.exercise_id, ordinal: before.phase,
        verdict: correct ? "correct" : "incorrect", reveal_answer: reveal, progress: started(after) }, { status });
    const http = vi.fn().mockResolvedValueOnce(Response.json(started(first)));
    if (lost) http.mockRejectedValueOnce(new TypeError("Lost after commit"));
    http.mockResolvedValueOnce(response(first, guide, false, lost ? 200 : 201, "28"));
    if (reload) http.mockResolvedValueOnce(Response.json(started(guide)));
    const retry = { ...guide, phase: 2 as const };
    if (!success) http.mockResolvedValueOnce(response(guide, retry, false));
    http.mockResolvedValueOnce(response(success ? guide : retry, next, success, 201, success ? null : "24"));
    vi.stubGlobal("fetch", http);
    const open = () => createActor(numericRunner, { input: { missionId: "curriculum", daily: true } }).start();
    let actor = open();
    try {
      await waitFor(actor, (state) => state.matches("RetryWithHint"));
      actor.send({ type: "SUBMIT", answer: "0", key: "original" });
      if (lost) {
        await waitFor(actor, (state) => state.matches("SubmitFailed"));
        actor.send({ type: "RETRY_REQUEST" });
      }
      await waitFor(actor, (state) => state.matches("Reveal"));
      actor.send({ type: "CONTINUE" });
      expect(edges.has("Reveal:ExercisePrompt")).toBe(true);
      if (reload) {
        actor.send({ type: "PAUSE" });
        expect(actor.getSnapshot().matches("KingdomHome")).toBe(true);
        actor.stop();
        actor = open();
      }
      await waitFor(actor, (state) => state.matches("ExercisePrompt"));
      expect(actor.getSnapshot().context.progress?.prompt).toEqual(guide);
      if (!success) {
        actor.send({ type: "SUBMIT", answer: "0", key: "guided-first" });
        await waitFor(actor, (state) => state.matches("VerdictIncorrect"));
        actor.send({ type: "CONTINUE" });
        expect(actor.getSnapshot().matches("RetryWithHint")).toBe(true);
        expect(actor.getSnapshot().context.progress?.prompt).toEqual(retry);
      }
      actor.send({ type: "SUBMIT", answer: success ? "24" : "0", key: "guided-final" });
      await waitFor(actor, (state) => state.matches(success ? "VerdictCorrect" : "Reveal"));
      actor.send({ type: "CONTINUE" });
      expect(actor.getSnapshot().matches("ExercisePrompt")).toBe(true);
      expect(actor.getSnapshot().context.progress?.prompt).toEqual(next);
      expect(http.mock.calls.every(([url]) => !url.endsWith("/help"))).toBe(true);
    } finally {
      actor.stop();
      vi.unstubAllGlobals();
    }
  }), { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 25 });
});

test("PBT-016 #223: only unanswered curriculum topics pause, without grading or carrying help", async () => {
  await fc.assert(fc.asyncProperty(
    fc.boolean(), fc.constantFrom<1 | 2>(1, 2), fc.boolean(), fc.boolean(), fc.boolean(),
    fc.constantFrom(...numberSkills, [original.parameters, null] as const),
    async (daily, phase, withHint, lost, stop, [parameters, guide]) => {
      const current = { ...original, parameters, phase, remaining: 2 };
      const support = guide ? { kind: "hint", facts: [], guide: { ...guide, example: null } } : hint;
      const result = stop ? expired : started({ ...replacement, remaining: 2 });
      const request = vi.fn().mockResolvedValueOnce(Response.json(started(current)));
      if (withHint) request.mockResolvedValueOnce(Response.json({
        ...support, progress: started({ ...current, assistance: "hint" }),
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
          expect(actor.getSnapshot().context.support).toEqual(support);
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

test.each(numberSkills)("daily and extra runner: saved help survives a retry and reload without another request (%j)", async (
  parameters, guide,
) => {
  const current = { ...original, parameters };
  const withHint = { ...current, assistance: "hint" as const };
  const withExample = { ...current, assistance: "example" as const };
  const example: DailyHelp = { kind: "example", facts: [], guide };
  const second = { ...withExample, phase: 2 as const, guidance: example };
  const http = vi.fn()
    .mockResolvedValueOnce(Response.json(started(current)))
    .mockResolvedValueOnce(Response.json({
      kind: "hint", facts: [], guide: { skill: guide.skill, example: null }, progress: started(withHint),
    }))
    .mockResolvedValueOnce(Response.json({ ...example, progress: started({ ...withExample, guidance: example }) }))
    .mockResolvedValueOnce(Response.json({
      attempt_id: topicKey, exercise_id: current.exercise_id,
      ordinal: 1, verdict: "incorrect", reveal_answer: null, progress: started(second),
    }, { status: 201 }))
    .mockResolvedValueOnce(Response.json(started(second)));
  vi.stubGlobal("fetch", http);
  const makeActor = () => createActor(numericRunner, { input: { missionId: "curriculum", daily: true } }).start();
  const first = makeActor();
  let reloaded: ReturnType<typeof makeActor> | undefined;
  try {
    await waitFor(first, (state) => state.matches("ExercisePrompt"));
    first.send({ type: "HELP", kind: "hint", key: "hint" });
    await waitFor(first, (state) => state.matches("ExercisePrompt"));
    expect(first.getSnapshot().context.support?.guide?.example).toBeNull();
    first.send({ type: "HELP", kind: "example", key: "example" });
    await waitFor(first, (state) => state.matches("ExercisePrompt"));
    expect(first.getSnapshot().context.support).toEqual(example);
    const answer = parameters.kind === "compare_natural" ? "="
      : parameters.kind === "neighbouring_multiples" ? "0|1" : "0";
    first.send({ type: "SUBMIT", answer, key: "answer" });
    await waitFor(first, (state) => state.matches("VerdictIncorrect"));
    first.send({ type: "CONTINUE" });
    expect(first.getSnapshot().matches("RetryWithHint")).toBe(true);
    expect(first.getSnapshot().context.support).toEqual(example);
    first.stop();
    reloaded = makeActor();
    await waitFor(reloaded, (state) => state.matches("RetryWithHint"));
    expect(reloaded.getSnapshot().context.support).toBeUndefined();
    expect(reloaded.getSnapshot().context.progress?.prompt?.guidance).toEqual(example);
    reloaded.send({ type: "HELP", kind: "example", key: "replay" });
    expect(reloaded.getSnapshot().matches("RetryWithHint")).toBe(true);
    expect(http.mock.calls.filter(([url]) => url.endsWith("/help"))).toHaveLength(2);
    expect(http.mock.calls.filter(([url]) => url.endsWith("/attempts"))).toHaveLength(1);
  } finally {
    first.stop();
    reloaded?.stop();
    vi.unstubAllGlobals();
  }
});

test.each([
  { parameters: numberSkills[0][0], guide: { skill: "comparison", example: [86, 68, 1] } },
  { parameters: numberSkills[0][0], guide: { skill: "comparison", example: [68, 86, -1] } },
  { parameters: numberSkills[0][0], guide: { skill: "comparison", example: [42, 47, 1] } },
  { parameters: numberSkills[0][0], guide: { skill: "comparison", example: null } },
  { parameters: numberSkills[0][0], guide: { ...numberSkills[0][1], instruction: "raw text" } },
  { parameters: numberSkills[1][0], guide: numberSkills[2][1] },
  { parameters: numberSkills[1][0], guide: { skill: "hundreds", example: [100, 225, 300] } },
  { parameters: numberSkills[1][0], guide: { skill: "hundreds", example: [0, 100, 200] } },
  { parameters: numberSkills[1][0], guide: null },
  { parameters: numberSkills[3][0], guide: { skill: "tens", example: [10, 20, 20] } },
  { parameters: { ...gradeFour, kind: "neighbouring_multiples", target: 21, step: 10 } as const,
    guide: { skill: "tens", example: [20, 22, 30] } },
  { parameters: numberSkills[4][0], guide: { skill: "addition", example: [25, 37, 62] } },
  { parameters: numberSkills[4][0], guide: { skill: "addition", example: [38, 24, 62] } },
  { parameters: numberSkills[4][0], guide: { skill: "addition", example: [46, 27, 74] } },
  { parameters: numberSkills[4][0], guide: { skill: "addition", example: [800, 201, 1001] } },
  { parameters: numberSkills[5][0], guide: { skill: "subtraction", example: [28, 64, -36] } },
  { parameters: numberSkills[5][0], guide: numberSkills[4][1] },
])("reject malformed or mismatched help before it reaches the mission runner (%j)", async ({ parameters, guide }) => {
  const current = { ...original, parameters };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json({
    kind: "example", facts: [], guide, progress: started(current),
  })));
  try {
    await expect(requestDailyHelp("curriculum", current, "example", "example")).rejects.toThrow();
  } finally {
    vi.unstubAllGlobals();
  }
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
    recovery_stage: "fresh", guidance: { kind: "hint", facts: [[6, 5, 30]] },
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
