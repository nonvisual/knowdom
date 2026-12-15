import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { clearPendingStart, readKidHome, startPractice, type KidHomeView } from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";

export async function restoreKidHome() {
  try {
    return await readKidHome();
  } catch {
    return undefined;
  }
}

export function useKidHome(initial: KidHomeView | undefined, onUnauthorized: () => void) {
  const client = useQueryClient();
  const queryKey = ["kidHome"];
  const query = useQuery({
    queryKey, queryFn: readKidHome, initialData: initial, enabled: false, retry: false,
  });
  const start = useMutation({ mutationFn: startPractice });
  const [running, setRunning] = useState<string>();

  function handleFailure(failure: unknown) {
    if (failure instanceof RequestError && failure.status === 401) onUnauthorized();
  }

  async function begin() {
    try {
      const mission = await start.mutateAsync();
      client.setQueryData<KidHomeView>(queryKey, (home) => home && { ...home, mission, status: mission.status });
      setRunning(mission.mission_id);
    } catch (failure) {
      handleFailure(failure);
    }
  }

  async function refresh() {
    start.reset();
    const result = await query.refetch();
    handleFailure(result.error);
  }

  function resume() {
    clearPendingStart();
    setRunning(query.data?.mission?.mission_id);
  }

  function returnHome() {
    setRunning(undefined);
    void refresh();
  }

  return {
    view: query.data, busy: query.isFetching || start.isPending,
    loadFailed: query.isError || (!query.data && !query.isFetching),
    startFailed: start.isError, begin, refresh, running, resume, returnHome,
  };
}
