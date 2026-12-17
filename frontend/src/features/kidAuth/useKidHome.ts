import { QueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { clearPendingStart, readKidHome, startPractice, type MissionType } from "../../api/firstMission";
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
  const start = useMutation({ mutationFn: startPractice }, client);

  function returnHome() {
    start.reset();
    void client.resetQueries({ queryKey: homeKey });
    setMissionId(undefined);
  }

  return {
    view: home.isError ? undefined : home.data,
    busy: home.isFetching || start.isPending,
    error: home.isError || start.isError,
    missionId,
    refresh: () => { start.reset(); void home.refetch(); },
    failedChoice: start.isError ? start.variables : undefined,
    start: (choice: MissionType) => {
      if (home.isError || home.isFetching || !home.data?.available_mission_types?.includes(choice)) return;
      start.mutate(choice, {
        onSuccess: (mission) => {
          if (mission.status === "started") setMissionId(mission.mission_id);
          else void client.resetQueries({ queryKey: homeKey });
        },
        onError: (error) => {
          if (error instanceof RequestError) {
            if (error.status === 401) onUnauthorized();
            if (error.code === "mission_type_unavailable" || error.code === "waiting_for_confirmation") {
              clearPendingStart();
              start.reset();
              void client.resetQueries({ queryKey: homeKey });
            }
          }
        },
      });
    },
    resume: () => {
      if (home.data?.status === "started" && home.data.mission?.status === "started") {
        clearPendingStart();
        setMissionId(home.data.mission.mission_id);
      }
    },
    returnHome,
  };
}
