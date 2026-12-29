import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { RequestError } from "../../api/onboarding";
import { confirmPracticePlan, previewStartingPlan, readPracticePlan } from "../../api/practiceRoutine";
import { confirmedPlanFromForm, type PlanConfirmation, type PracticePlan } from "../../shared/practiceRoutine";
import type { Parent } from "./useParentHistory";

export type PracticePlanSession = Pick<Parent, "token" | "onUnauthorized"> & { kidId?: string };

function authorized<T>(
  session: PracticePlanSession, access: string | null, action: (token: string) => Promise<T>, signal?: AbortSignal,
) {
  return (async () => {
    try {
      if (!access) throw new RequestError(401);
      return await action(access);
    } catch (error) {
      if (!signal?.aborted && access === session.token() &&
          error instanceof RequestError && error.status === 401) session.onUnauthorized();
      throw error;
    }
  })();
}

const queryOptions = { retry: false, gcTime: 0, refetchOnWindowFocus: false, refetchOnReconnect: false } as const;

export function usePlanPreview(session: PracticePlanSession, accepted: PracticePlan | undefined, limit?: number) {
  const query = useQuery({
    ...queryOptions,
    queryKey: ["parent", session.kidId ?? "setup", "practice-plan-preview", accepted?.version, limit],
    enabled: limit !== undefined && accepted?.limit_minutes !== limit,
    queryFn: ({ signal }) => authorized(session, session.token(), async (token) => {
      if (limit === undefined) throw new Error("Cannot preview without a time limit.");
      if (!session.kidId) return { recommendation: await previewStartingPlan(token, limit, signal) };
      return await readPracticePlan(token, session.kidId, signal, limit);
    }, signal),
  });
  const stale = Boolean(query.data && "version" in query.data && accepted?.version !== query.data.version);
  return {
    recommendation: limit !== undefined && limit === accepted?.limit_minutes ? accepted.recommendation :
      stale ? undefined : query.data?.recommendation,
    stale, query,
  };
}

export function usePracticeRoutine(parent: Parent) {
  const client = useQueryClient();
  const queryKey = ["parent", parent.kidId, "practice-plan"];
  const [invalid, setInvalid] = useState(false);

  const query = useQuery({
    ...queryOptions,
    queryKey,
    queryFn: ({ signal }) =>
      authorized(parent, parent.token(), (token) => readPracticePlan(token, parent.kidId, signal), signal),
  });

  const mutation = useMutation({
    mutationFn: ({ access, plan }: { access: string | null; plan: PlanConfirmation }) =>
      authorized(parent, access, (token) => confirmPracticePlan(token, parent.kidId, plan)),
    onSuccess: async (data, { access }) => {
      if (access !== parent.token()) return;
      await client.cancelQueries({ queryKey, exact: true });
      if (access === parent.token()) client.setQueryData(queryKey, data);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending || mutation.error instanceof RequestError && mutation.error.status === 409) return;
    const parsed = confirmedPlanFromForm(new FormData(event.currentTarget));
    setInvalid(!parsed.success);
    if (parsed.success) mutation.mutate({ access: parent.token(), plan: parsed.data });
  }

  const stale = mutation.error instanceof RequestError && mutation.error.status === 409;

  function edit() {
    setInvalid(false);
    if (!stale) mutation.reset();
  }

  async function reload() {
    const access = parent.token();
    const refreshed = await query.refetch();
    if (refreshed.isSuccess && access === parent.token()) {
      edit();
      mutation.reset();
    }
  }

  return { query, mutation, invalid, stale, reload, submit, edit };
}
