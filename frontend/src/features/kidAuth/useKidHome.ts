import { QueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { readKidHome, startFirstMission } from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";

const homeKey = ["kid-home"] as const;

export function useKidHome(onUnauthorized: () => void) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: {
      queries: { gcTime: 0, networkMode: "always" },
      mutations: { gcTime: 0, networkMode: "always" },
    },
  }));
  const [missionId, setMissionId] = useState<string>();
  const key = useRef<string>(undefined);
  const home = useQuery({
    queryKey: homeKey,
    enabled: missionId === undefined,
    retry: false,
    queryFn: async ({ signal }) => {
      try {
        return await readKidHome(signal);
      } catch (error) {
        if (!signal.aborted && error instanceof RequestError && error.status === 401) onUnauthorized();
        throw error;
      }
    },
  }, client);
  const start = useMutation({ mutationFn: startFirstMission }, client);

  function returnHome() {
    start.reset();
    void client.resetQueries({ queryKey: homeKey });
    setMissionId(undefined);
  }

  return {
    view: home.data,
    busy: home.isFetching || start.isPending,
    error: home.isError || start.isError,
    missionId,
    refresh: () => { start.reset(); void home.refetch(); },
    start: () => {
      key.current ??= crypto.randomUUID();
      start.mutate(key.current, {
        onSuccess: (mission) => {
          key.current = undefined;
          if (mission.status === "started") setMissionId(mission.mission_id);
          else void client.resetQueries({ queryKey: homeKey });
        },
        onError: (error) => {
          if (error instanceof RequestError && error.status === 401) onUnauthorized();
        },
      });
    },
    resume: () => {
      if (home.data?.mission) setMissionId(home.data.mission.mission_id);
    },
    returnHome,
  };
}
