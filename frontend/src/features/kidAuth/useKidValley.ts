import { useMutation, useQuery, type QueryClient } from "@tanstack/react-query";
import { useCallback, useMemo, useRef, useState } from "react";

import { RequestError } from "../../api/onboarding";
import {
  changeValley, definitiveValleyError, readPendingValley, readValley,
  type Forecast, type Offer, type PendingAction, type Valley, type ValleySite,
} from "../../api/valley";

export function useKidValley(
  client: QueryClient, scope: string, mission: string | undefined, showingResult: boolean,
  onUnauthorized: () => void, updateBalance: (balance: number) => void,
) {
  const key = useMemo(() => ["kid-valley", scope] as const, [scope]);
  const [visit, setVisit] = useState<{ site?: ValleySite; outcome?: Forecast }>();
  const [pending, setPending] = useState(() => readPendingValley(scope));
  const [before, setBefore] = useState<{ mission?: string; baseline?: Pick<Valley, "turn" | "wish"> }>({});
  const active = useRef<AbortController>(null);
  const submitting = useRef(false);
  const lessonRevision = useRef(0);
  const bindSession = useCallback((element: HTMLElement | null) => {
    if (!element) return;
    const lifetime = new AbortController();
    active.current = lifetime;
    return () => lifetime.abort();
  }, []);

  const query = useQuery({
    queryKey: key,
    enabled: Boolean(visit) || !mission || showingResult,
    retry: false,
    queryFn: async ({ signal }) => {
      try {
        return await readValley(signal);
      } catch (error) {
        if (!signal.aborted && !active.current?.signal.aborted && error instanceof RequestError && error.status === 401) {
          onUnauthorized();
        }
        throw error;
      }
    },
  }, client);

  // Freeze the pre-lesson chapter when we enter the runner. If we didn't
  // have a valid snapshot then, only report readiness, not causal outcomes.
  if (before.mission !== mission) {
    const snapshot = mission && query.isSuccess ? query.data : undefined;
    setBefore({ mission, baseline: snapshot && { turn: snapshot.turn, wish: snapshot.wish } });
  }
  const change = useMutation({
    mutationFn: ({ attempt, signal }: { attempt: PendingAction; signal: AbortSignal }) => changeValley(attempt, signal),
  }, client);
  const discardOldSnapshot = useCallback(() => {
    lessonRevision.current++;
    void client.resetQueries({ queryKey: key });
  }, [client, key]);

  function send(attempt: PendingAction, afterSave?: (updated: Valley) => void) {
    const signal = active.current?.signal;
    if (!signal || signal.aborted || submitting.current) return;
    submitting.current = true;
    const revision = lessonRevision.current;
    void client.cancelQueries({ queryKey: key });
    change.mutate({ attempt, signal }, {
      onSuccess: (updated) => {
        if (signal.aborted) return;
        if (revision === lessonRevision.current) {
          void client.cancelQueries({ queryKey: key });
          client.setQueryData<Valley>(key, updated);
          updateBalance(updated.balance);
        } else {
          void client.invalidateQueries({ queryKey: key });
        }
        setPending(undefined);
      },
      onError: (error) => {
        if (signal.aborted) return;
        if (error instanceof RequestError && error.status === 401) onUnauthorized();
        if (definitiveValleyError(error)) {
          setPending(undefined);
          void query.refetch();
        } else {
          setPending(attempt);
        }
      },
      onSettled: (updated) => {
        submitting.current = false;
        if (updated && !signal.aborted && revision === lessonRevision.current) afterSave?.(updated);
      },
    });
  }

  function act(offer: Offer, afterSave?: (updated: Valley) => void) {
    if (pending || offer.blocked || query.isFetching || query.isError) return;
    send({ scope, key: crypto.randomUUID(), command: offer.command }, afterSave);
  }

  return {
    open: Boolean(visit), site: visit?.site, outcome: visit?.outcome, kingdom: query.data, baseline: before.baseline,
    error: query.isError, checking: query.isFetching, saving: change.isPending, saveError: change.isError,
    retrySave: pending ? () => send(pending) : undefined,
    act, bindSession,
    enter: (site?: ValleySite, outcome?: Forecast) => {
      setVisit({ site, outcome });
      void query.refetch();
    },
    leave: () => {
      if (query.isSuccess) updateBalance(query.data.balance);
      setVisit(undefined);
    },
    clearSaveError: () => { if (!submitting.current && !pending) change.reset(); },
    retry: () => { void query.refetch(); },
    discardOldSnapshot,
  };
}
