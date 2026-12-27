import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { RequestError } from "../../api/onboarding";
import { readPracticeFocus, writePracticeFocus, type FocusSelection } from "../../api/practiceFocus";
import type { Parent } from "./useParentHistory";

export function usePracticeFocus(parent: Parent, finishFocus: (documentId: string) => void) {
  const client = useQueryClient();
  const queryKey = ["parent", parent.kidId, "practice-focus"];
  async function authorized<T>(action: (access: string) => Promise<T>, signal?: AbortSignal) {
    const access = parent.token();
    try {
      if (!access) throw new RequestError(401);
      return await action(access);
    } catch (error) {
      if (!signal?.aborted && error instanceof RequestError && error.status === 401 &&
          access === parent.token()) parent.onUnauthorized();
      throw error;
    }
  }
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) => authorized((access) => readPracticeFocus(access, parent.kidId, signal), signal),
    retry: false,
  });
  const mutation = useMutation({
    onMutate: () => parent.token(),
    mutationFn: (selection: FocusSelection | null) =>
      authorized((access) => writePracticeFocus(access, parent.kidId, selection)),
    onSuccess: async (data, selection, access) => {
      await client.cancelQueries({ queryKey, exact: true });
      if (access !== parent.token()) return;
      client.setQueryData(queryKey, data);
      if (selection) finishFocus(selection.document_id);
    },
  });
  return { query, mutation };
}

export type PracticeFocus = ReturnType<typeof usePracticeFocus>;

export function needsNewWorksheet(error: unknown) {
  return error instanceof RequestError && [404, 409, 410].includes(error.status);
}
