import fc from "fast-check";
import { expect, test, vi } from "vitest";
import { createActor, fromPromise, waitFor } from "xstate";

import type { MissionProgress, NumericPrompt } from "../../api/numericMission";
import { RequestError } from "../../api/onboarding";
import { numericRunner } from "./numericRunnerMachine";
import { canEditSplit, splitRows } from "./splitWorking";

// Example from docs/15-staged-answers.md; the prompt contains no quotients.
const exercise: NumericPrompt = {
  exercise_id: "split",
  phase: 1,
  remaining: 12,
  parameters: {
    layout: "a3_split_division_v1", topic_id: "A3", operation: "division",
    blank_position: "result", operands: [84, 4, 80, 4],
  },
};
const progress = (prompt: NumericPrompt): MissionProgress => ({ status: "started", reward: null, prompt });
const sendOptions = { seed: Number(process.env.KNOWDOM_PROPERTY_SEED ?? 23), numRuns: 100 };

test("PBT-017: row navigation never submits, bypasses a dependency, or preserves a stale total", async () => {
  const actions = fc.oneof(
    fc.constant({ type: "SPLIT_CONFIRM" } as const),
    fc.constantFrom(...splitRows).map((row) => ({ type: "SPLIT_EDIT", row } as const)),
    fc.constantFrom("", "1", "19", "20", "21", "2x").map((value) => ({ type: "SPLIT_CHANGE", value } as const)),
  );
  await fc.assert(fc.asyncProperty(fc.array(actions), fc.boolean(), async (events, resumed) => {
    const saved = { left: "19", right: "2", total: "21", wrong: "left" } as const;
    const prompt = resumed ? { ...exercise, phase: 2 as const, split_retry: saved } : exercise;
    const submit = vi.fn();
    const machine = numericRunner.provide({
      actors: { load: fromPromise(async () => progress(prompt)), submit: fromPromise(submit) },
    });
    const actor = createActor(machine, { input: { missionId: "worksheet" } }).start();
    const entry = resumed ? "RetryWithHint" : "ExercisePrompt";
    try {
      await waitFor(actor, (state) => state.matches(entry));
      expect(actor.getSnapshot().context.split).toMatchObject({
        row: "left", values: resumed ? { left: "19", right: "2", total: "21" } : { left: "", right: "", total: "" },
      });
      actor.send({ type: "SUBMIT", answer: "21", key: "scalar" });
      actor.send({ type: "SPLIT_SUBMIT", key: "early" });
      for (const event of events) {
        const before = actor.getSnapshot().context.split!;
        actor.send(event);
        const state = actor.getSnapshot();
        const after = state.context.split!;
        expect(state.value).toBe(entry);
        expect(canEditSplit(after, after.row)).toBe(true);
        expect(state.context.pending).toBeUndefined();
        expect(state.context.progress?.prompt).toEqual(prompt);
        expect(after.values.total === "" || (after.confirmed.left && after.confirmed.right)).toBe(true);
        if (event.type === "SPLIT_CHANGE" && before.row !== "total" && before.values[before.row] !== event.value) {
          expect(after.values.total).toBe("");
          expect(after.values[before.row === "left" ? "right" : "left"])
            .toBe(before.values[before.row === "left" ? "right" : "left"]);
        }
      }
      expect(submit).not.toHaveBeenCalled();
      actor.send({ type: "PAUSE" });
      expect(actor.getSnapshot().matches("KingdomHome")).toBe(true);
      expect(actor.getSnapshot().context.split).toBeUndefined();
    } finally {
      actor.stop();
    }
  }), sendOptions);
});

test.each(splitRows)("a persisted first error restores focus to %s", async (wrong) => {
  const saved = { left: "20", right: "1", total: "21", [wrong]: "0", wrong };
  const machine = numericRunner.provide({
    actors: { load: fromPromise(async () => progress({ ...exercise, phase: 2, split_retry: saved })) },
  });
  const actor = createActor(machine, { input: { missionId: "worksheet" } }).start();
  try {
    await waitFor(actor, (state) => state.matches("RetryWithHint"));
    expect(actor.getSnapshot().context.split).toMatchObject({ row: wrong, values: { [wrong]: "0" } });
  } finally {
    actor.stop();
  }
});

test("a lost split reply freezes the tuple and edits until replay; a lock discards the draft", async () => {
  const send = vi.fn()
    .mockRejectedValueOnce(new TypeError("Reply lost"))
    .mockRejectedValueOnce(new RequestError(401, "unauthorized"));
  const machine = numericRunner.provide({
    actors: { load: fromPromise(async () => progress(exercise)), submit: fromPromise(send) },
  });
  const actor = createActor(machine, { input: { missionId: "worksheet" } }).start();
  try {
    await waitFor(actor, (state) => state.matches("ExercisePrompt"));
    for (const value of ["19", "2"]) {
      actor.send({ type: "SPLIT_CHANGE", value });
      actor.send({ type: "SPLIT_CONFIRM" });
    }
    actor.send({ type: "SPLIT_CHANGE", value: "21" });
    actor.send({ type: "SPLIT_SUBMIT", key: "original", activeMs: 100 });
    await waitFor(actor, (state) => state.matches("SubmitFailed"));
    const pending = actor.getSnapshot().context.pending;
    expect(pending).toMatchObject({
      answer: { left: "19", right: "2", total: "21", layout: "a3_split_division_v1" },
      key: "original", activeMs: 100,
    });
    actor.send({ type: "SPLIT_CHANGE", value: "999" });
    actor.send({ type: "SPLIT_SUBMIT", key: "new" });
    actor.send({ type: "RELOAD" });
    expect(actor.getSnapshot().matches("SubmitFailed")).toBe(true);
    actor.send({ type: "RETRY_REQUEST" });
    await waitFor(actor, (state) => state.matches("Locked"));
    expect(send.mock.calls.map(([call]) => call.input.pending)).toEqual([pending, pending]);
    expect(actor.getSnapshot().context.split).toBeUndefined();
    expect(actor.getSnapshot().context.pending).toBeUndefined();
  } finally {
    actor.stop();
  }
});
