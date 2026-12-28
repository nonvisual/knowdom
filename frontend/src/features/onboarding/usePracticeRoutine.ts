import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { RequestError } from "../../api/onboarding";
import { readPracticeRoutine, writePracticeRoutine } from "../../api/practiceRoutine";
import { routineFromForm, type PracticeRoutine } from "../../shared/practiceRoutine";
import type { Parent } from "./useParentHistory";

export function usePracticeRoutine(parent: Parent) {
  const client = useQueryClient();
  const queryKey = ["parent", parent.kidId, "practice-routine"];
  const [invalid, setInvalid] = useState(false);

  async function authorized<T>(access: string | null, action: (token: string) => Promise<T>, signal?: AbortSignal) {
    try {
      if (!access) throw new RequestError(401);
      return await action(access);
    } catch (error) {
      if (!signal?.aborted && access === parent.token() &&
          error instanceof RequestError && error.status === 401) parent.onUnauthorized();
      throw error;
    }
  }

  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) =>
      authorized(parent.token(), (token) => readPracticeRoutine(token, parent.kidId, signal), signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });

  const mutation = useMutation({
    mutationFn: ({ access, routine }: { access: string | null; routine: PracticeRoutine }) =>
      authorized(access, (token) => writePracticeRoutine(token, parent.kidId, routine)),
    onSuccess: async (data, { access }) => {
      if (access !== parent.token()) return;
      await client.cancelQueries({ queryKey, exact: true });
      if (access === parent.token()) client.setQueryData(queryKey, data);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending) return;
    const parsed = routineFromForm(new FormData(event.currentTarget));
    setInvalid(!parsed.success);
    if (parsed.success) mutation.mutate({ access: parent.token(), routine: parsed.data });
  }

  function edit() {
    setInvalid(false);
    mutation.reset();
  }

  return { query, mutation, invalid, submit, edit };
}
