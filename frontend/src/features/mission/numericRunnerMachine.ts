import { assign, fromPromise, setup } from "xstate";

import {
  deferNumericTopic, readNumericMission, requestDailyHelp, submitNumericAnswer, type DailyHelp,
  type MissionProgress, type NumericPrompt, type NumericVerdict,
} from "../../api/numericMission";
import { RequestError } from "../../api/onboarding";

type Submission = { answer: string; key: string; activeMs?: number | undefined };
type Pending = Submission & { prompt: NumericPrompt };
type HelpRequest = { kind: DailyHelp["kind"]; key: string };
type RunnerContext = {
  missionId: string;
  daily?: boolean;
  helpRequest?: HelpRequest;
  deferKey?: string;
  topicDeferred?: boolean;
  support?: DailyHelp;
  progress?: MissionProgress;
  verdict?: NumericVerdict;
  pending?: Pending;
  animateReward?: boolean;
};
type RunnerEvent =
  | ({ type: "HELP" } & HelpRequest)
  | { type: "DEFER"; key: string }
  | { type: "PAUSE" }
  | ({ type: "SUBMIT" } & Submission)
  | { type: "CONTINUE" }
  | { type: "PRACTISE_AGAIN" }
  | { type: "RELOAD" }
  | { type: "RETRY_REQUEST" };

function authFailure(error: unknown) {
  return error instanceof RequestError && error.status === 401;
}

export function canDeferTopic({ daily, progress }: RunnerContext) {
  return daily === true && progress?.prompt?.phase === 1;
}

function currentSupport(previous: NumericPrompt | null | undefined, progress: MissionProgress | undefined,
  support: DailyHelp | undefined) {
  const prompt = progress?.prompt;
  if (!support || !prompt || prompt.exercise_id !== previous?.exercise_id || prompt.assistance !== support.kind) {
    return undefined;
  }
  // Prefer the saved payload when available. Keep a separate view value
  // for explicitly requested help so the runner can focus its announcement.
  return prompt.guidance?.kind === support.kind ? { ...prompt.guidance } : support;
}

export const numericRunner = setup({
  types: {
    context: {} as RunnerContext,
    events: {} as RunnerEvent,
    input: {} as { missionId: string; daily?: boolean },
  },
  actors: {
    load: fromPromise(({ input }: { input: string }) => readNumericMission(input)),
    defer: fromPromise(({ input }: { input: RunnerContext }) => {
      const { missionId, progress, deferKey } = input;
      if (!progress?.prompt || !deferKey) throw new Error("Missing topic pause request.");
      return deferNumericTopic(missionId, progress.prompt.exercise_id, deferKey);
    }),
    help: fromPromise(({ input }: { input: RunnerContext }) => {
      const { missionId, progress, helpRequest } = input;
      if (!progress?.prompt || !helpRequest) throw new Error("Missing help request.");
      return requestDailyHelp(missionId, progress.prompt, helpRequest.kind, helpRequest.key);
    }),
    submit: fromPromise(({ input }: { input: { missionId: string; pending?: Pending } }) => {
      if (!input.pending) throw new Error("Missing pending answer.");
      const { prompt, answer, key } = input.pending;
      return submitNumericAnswer(input.missionId, prompt, answer, key, input.pending.activeMs);
    }),
  },
  guards: {
    canDefer: ({ context }) => canDeferTopic(context),
    canHelp: ({ context, event }) => {
      const prompt = context.progress?.prompt;
      if (!context.daily || !prompt || event.type !== "HELP") return false;
      const support = context.support ?? prompt.guidance;
      if (support) return support.kind === "hint" && event.kind === "example";
      return event.kind === (prompt.assistance ?? "hint");
    },
    retryPrompt: ({ context }) => context.progress?.prompt?.phase === 2,
    hasPrompt: ({ context }) => context.progress?.status === "started",
    hasReward: ({ context }) => context.animateReward === true && (context.progress?.reward?.amount ?? 0) > 0,
    isComplete: ({ context }) => context.progress?.status === "completed",
    hasAnswer: ({ context, event }) => event.type === "SUBMIT" && Boolean(event.answer.trim())
      && context.progress?.status === "started",
  },
  actions: {
    applyDeferral: assign((_, progress: MissionProgress) => ({
      progress, topicDeferred: true, deferKey: undefined, support: undefined, animateReward: false,
    })),
    saveHelp: assign({ helpRequest: ({ event }) => event.type === "HELP" ? { kind: event.kind, key: event.key } : undefined }),
    returnHome: () => undefined,
    showResult: () => undefined,
    savePending: assign(({ context, event }) => {
      if (event.type !== "SUBMIT" || context.progress?.status !== "started") return {};
      return { pending: { prompt: context.progress.prompt, answer: event.answer,
        key: event.key, activeMs: event.activeMs } };
    }),
    clearFeedback: assign({ pending: undefined, verdict: undefined }),
  },
}).createMachine({
  id: "numericRunner",
  context: ({ input }) => input,
  initial: "MissionBriefing",
  states: {
    MissionBriefing: {
      entry: assign({ support: undefined, helpRequest: undefined, deferKey: undefined, topicDeferred: undefined }),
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
      on: {
        SUBMIT: { target: "VerdictPending", guard: "hasAnswer", actions: "savePending" },
        HELP: { target: "HelpPending", guard: "canHelp", actions: "saveHelp" },
        DEFER: { target: "DeferPending", guard: "canDefer", actions: assign({
          deferKey: ({ event }) => event.key, topicDeferred: undefined,
        }) },
        PAUSE: "KingdomHome",
      },
    },
    RetryWithHint: {
      on: {
        SUBMIT: { target: "VerdictPending", guard: "hasAnswer", actions: "savePending" },
        HELP: { target: "HelpPending", guard: "canHelp", actions: "saveHelp" },
        PAUSE: "KingdomHome",
      },
    },
    HelpPending: {
      invoke: {
        src: "help", input: ({ context }) => context,
        onDone: {
          target: "RestoreProgress",
          actions: assign(({ context, event }) => {
            const { progress, ...support } = event.output;
            return {
              progress, helpRequest: undefined, animateReward: false,
              support: currentSupport(context.progress?.prompt, progress, support),
            };
          }),
        },
        onError: [
          { target: "Locked", guard: ({ event }) => authFailure(event.error) },
          { target: "MissionBriefing", guard: ({ event }) =>
            event.error instanceof RequestError && event.error.status === 409 },
          { target: "HelpFailed" },
        ],
      },
    },
    HelpFailed: {
      on: { RETRY_REQUEST: "HelpPending", RELOAD: "MissionBriefing" },
    },
    DeferPending: {
      invoke: {
        src: "defer", input: ({ context }) => context,
        onDone: [
          {
            target: "KingdomHome",
            guard: ({ event }) => event.output.status === "expired",
            actions: { type: "applyDeferral", params: ({ event }) => event.output },
          },
          {
            target: "RestoreProgress",
            actions: { type: "applyDeferral", params: ({ event }) => event.output },
          },
        ],
        onError: [
          { target: "Locked", guard: ({ event }) => authFailure(event.error) },
          { target: "MissionBriefing", guard: ({ event }) =>
            event.error instanceof RequestError && event.error.status === 409 },
          { target: "DeferFailed" },
        ],
      },
    },
    DeferFailed: {
      on: { RETRY_REQUEST: "DeferPending", RELOAD: "MissionBriefing" },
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
        support: currentSupport(context.pending?.prompt, context.verdict?.progress, context.support),
        animateReward: context.verdict?.created,
        topicDeferred: undefined,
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
    RewardMoment: { on: { PRACTISE_AGAIN: "KingdomHome" } },
    MissionComplete: {
      entry: "showResult",
      always: { target: "RewardMoment", guard: "hasReward" },
      on: { PRACTISE_AGAIN: "KingdomHome" },
    },
    KingdomHome: { type: "final", entry: "returnHome" },
    Unavailable: {},
    Locked: { entry: assign({ progress: undefined, verdict: undefined, pending: undefined,
      support: undefined, helpRequest: undefined, deferKey: undefined, topicDeferred: undefined }) },
  },
});
