import { assign, fromPromise, setup } from "xstate";

import { startPractice } from "../../api/firstMission";
import {
  readNumericMission, submitNumericAnswer,
  type MissionProgress, type NumericPrompt, type NumericVerdict,
} from "../../api/numericMission";
import { RequestError } from "../../api/onboarding";

type Submission = { answer: string; key: string; activeMs?: number | undefined };
type Pending = Submission & { prompt: NumericPrompt };
type RunnerContext = {
  missionId: string;
  progress?: MissionProgress;
  verdict?: NumericVerdict;
  pending?: Pending;
  animateReward?: boolean;
};
type RunnerEvent =
  | ({ type: "SUBMIT" } & Submission)
  | { type: "CONTINUE" }
  | { type: "PRACTISE_AGAIN" }
  | { type: "RELOAD" }
  | { type: "RETRY_REQUEST" };

function authFailure(error: unknown) {
  return error instanceof RequestError && error.status === 401;
}

export const numericRunner = setup({
  types: {
    context: {} as RunnerContext,
    events: {} as RunnerEvent,
    input: {} as { missionId: string },
  },
  actors: {
    start: fromPromise(() => startPractice()),
    load: fromPromise(({ input }: { input: string }) => readNumericMission(input)),
    submit: fromPromise(({ input }: { input: { missionId: string; pending?: Pending } }) => {
      if (!input.pending) throw new Error("Missing pending answer.");
      const { prompt, answer, key } = input.pending;
      return submitNumericAnswer(input.missionId, prompt, answer, key, input.pending.activeMs);
    }),
  },
  guards: {
    retryPrompt: ({ context }) => context.progress?.prompt?.phase === 2,
    hasPrompt: ({ context }) => context.progress?.status === "started",
    hasReward: ({ context }) => context.animateReward === true && (context.progress?.reward?.amount ?? 0) > 0,
    isComplete: ({ context }) => context.progress?.status === "completed",
    hasAnswer: ({ context, event }) => event.type === "SUBMIT" && Boolean(event.answer.trim())
      && context.progress?.status === "started",
  },
  actions: {
    returnHome: () => undefined,
    savePending: assign(({ context, event }) => {
      if (event.type !== "SUBMIT" || context.progress?.status !== "started") return {};
      return { pending: { prompt: context.progress.prompt, answer: event.answer,
        key: event.key, activeMs: event.activeMs } };
    }),
    clearFeedback: assign({ pending: undefined, verdict: undefined }),
  },
}).createMachine({
  id: "numericRunner",
  context: ({ input }) => ({ missionId: input.missionId }),
  initial: "MissionBriefing",
  states: {
    MissionBriefing: {
      invoke: {
        src: "load", input: ({ context }) => context.missionId,
        onDone: { target: "RestoreProgress", actions: assign({ progress: ({ event }) => event.output }) },
        onError: [
          { target: "Locked", guard: ({ event }) => authFailure(event.error) },
          { target: "LoadFailed" },
        ],
      },
    },
    RestoreProgress: {
      always: [
        { target: "RetryWithHint", guard: "retryPrompt" },
        { target: "ExercisePrompt", guard: "hasPrompt" },
        { target: "MissionComplete", guard: "isComplete" },
        { target: "Unavailable" },
      ],
    },
    ExercisePrompt: {
      on: { SUBMIT: { target: "VerdictPending", guard: "hasAnswer", actions: "savePending" } },
    },
    RetryWithHint: {
      on: { SUBMIT: { target: "VerdictPending", guard: "hasAnswer", actions: "savePending" } },
    },
    VerdictPending: {
      invoke: {
        src: "submit", input: ({ context }) => ({ missionId: context.missionId, pending: context.pending }),
        onDone: [
          {
            target: "VerdictCorrect", guard: ({ event }) => event.output.verdict === "correct",
            actions: assign({ verdict: ({ event }) => event.output }),
          },
          {
            target: "VerdictIncorrect", guard: ({ event }) => event.output.ordinal === 1,
            actions: assign({ verdict: ({ event }) => event.output }),
          },
          { target: "Reveal", actions: assign({ verdict: ({ event }) => event.output }) },
        ],
        onError: [
          { target: "Locked", guard: ({ event }) => authFailure(event.error) },
          {
            target: "InvalidAnswer",
            guard: ({ event }) => event.error instanceof RequestError && event.error.code === "invalid_answer",
          },
          {
            target: "MissionBriefing", actions: "clearFeedback",
            guard: ({ event }) => event.error instanceof RequestError && event.error.status === 409,
          },
          { target: "SubmitFailed" },
        ],
      },
    },
    VerdictCorrect: { on: { CONTINUE: "Advance" } },
    VerdictIncorrect: { on: { CONTINUE: "Advance" } },
    Reveal: { on: { CONTINUE: "Advance" } },
    Advance: {
      entry: assign(({ context }) => ({
        progress: context.verdict?.progress,
        animateReward: context.verdict?.created,
        pending: undefined,
        verdict: undefined,
      })),
      always: "RestoreProgress",
    },
    InvalidAnswer: { on: { CONTINUE: { target: "RestoreProgress", actions: "clearFeedback" } } },
    SubmitFailed: {
      on: { RETRY_REQUEST: "VerdictPending", RELOAD: { target: "MissionBriefing", actions: "clearFeedback" } },
    },
    LoadFailed: { on: { RELOAD: "MissionBriefing" } },
    RewardMoment: { on: { PRACTISE_AGAIN: "StartingPractice" } },
    MissionComplete: {
      always: { target: "RewardMoment", guard: "hasReward" },
      on: { PRACTISE_AGAIN: "StartingPractice" },
    },
    StartingPractice: {
      invoke: {
        src: "start",
        onDone: [
          {
            guard: ({ event }) => event.output.status === "started",
            target: "MissionBriefing",
            actions: assign({
              missionId: ({ event }) => event.output.mission_id,
              progress: undefined, animateReward: undefined, pending: undefined, verdict: undefined,
            }),
          },
          { target: "KingdomHome" },
        ],
        onError: [
          { target: "Locked", guard: ({ event }) => authFailure(event.error) },
          { target: "StartFailed" },
        ],
      },
    },
    StartFailed: { on: { PRACTISE_AGAIN: "StartingPractice" } },
    KingdomHome: { type: "final", entry: "returnHome" },
    Unavailable: {},
    Locked: { entry: assign({ progress: undefined, verdict: undefined, pending: undefined }) },
  },
});
