import { useMutation, useQuery, type QueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import { changeKingdom, readKingdom, type KingdomCommand } from "../../api/kingdom";
import { RequestError } from "../../api/onboarding";

const key = ["kid-kingdom"] as const;

export function useKidKingdom(
  client: QueryClient, showingResult: boolean, onUnauthorized: () => void, updateBalance: (balance: number) => void,
  showWelcome: boolean,
) {
  const [open, setOpen] = useState(false);
  const submitting = useRef(false);
  const lessonRevision = useRef(0);
  const query = useQuery({
    queryKey: key,
    enabled: open || showingResult || showWelcome,
    retry: false,
    queryFn: async ({ signal }) => {
      try {
        return await readKingdom(signal);
      } catch (error) {
        if (!signal.aborted && error instanceof RequestError && error.status === 401) onUnauthorized();
        throw error;
      }
    },
  }, client);
  const change = useMutation({ mutationFn: changeKingdom }, client);
  const discardOldSnapshot = useCallback(() => {
    lessonRevision.current++;
    void client.resetQueries({ queryKey: key });
  }, [client]);

  function clearSaveError() {
    if (!submitting.current) change.reset();
  }

  function act(command: KingdomCommand, afterSave?: () => void) {
    if (submitting.current) return;
    submitting.current = true;
    const revision = lessonRevision.current;
    void client.cancelQueries({ queryKey: key });
    change.mutate(command, {
      onSuccess: (updated) => {
        if (revision === lessonRevision.current) {
          void client.cancelQueries({ queryKey: key });
          client.setQueryData(key, updated);
          updateBalance(updated.balance);
        } else {
          // A lesson finished while a town change was in flight. Read both changes together.
          void client.invalidateQueries({ queryKey: key });
        }
        afterSave?.();
      },
      onError: (error) => {
        if (error instanceof RequestError && error.status === 401) onUnauthorized();
        if (error instanceof RequestError && [400, 409, 422].includes(error.status)) {
          void query.refetch();
        }
      },
      onSettled: () => { submitting.current = false; },
    });
  }

  return {
    open,
    kingdom: query.data,
    error: query.isError,
    saving: change.isPending,
    saveError: change.isError,
    act,
    enter: () => {
      clearSaveError();
      setOpen(true);
      if (showingResult && !query.data) void query.refetch();
    },
    leave: () => { setOpen(false); },
    clearSaveError,
    retry: () => { void query.refetch(); },
    discardOldSnapshot,
  };
}
