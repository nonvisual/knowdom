import { QueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { useCallback, useState } from "react";

import { clearPendingStart, missionSize, readKidHome, startPractice, type MissionType, type PracticeMission } from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";

const homeKey = ["kid-home"] as const;

function runnerInput(mission: PracticeMission) {
  return { id: mission.mission_id, curriculum: mission.source_receipt_id === null, count: missionSize(mission) };
}

export function useKidHome(onUnauthorized: () => void) {
  const [client] = useState(() => new QueryClient({
    defaultOptions: {
      queries: { gcTime: 0, networkMode: "always" },
      mutations: { gcTime: 0, networkMode: "always" },
    },
  }));
  const [running, setRunning] = useState<ReturnType<typeof runnerInput>>();
  const [showingResult, setShowingResult] = useState(false);
  const [topicStopped, setTopicStopped] = useState(false);
  const home = useQuery({
    queryKey: homeKey,
    enabled: !running || showingResult,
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
  const start = useMutation({ mutationFn: ({ choice, afterMissionId, practiceDate }: {
    choice: MissionType; afterMissionId?: string; practiceDate?: string;
  }) => startPractice(choice, afterMissionId, practiceDate) }, client);

  const showResult = useCallback(() => {
    if (running?.curriculum) setShowingResult(true);
  }, [running?.curriculum]);

  function returnHome(reason?: "topic-paused") {
    start.reset();
    setTopicStopped(reason === "topic-paused");
    setShowingResult(false);
    void client.resetQueries({ queryKey: homeKey });
    setRunning(undefined);
  }

  return {
    view: home.isError ? undefined : home.data,
    busy: home.isFetching || start.isPending,
    error: home.isError || start.isError,
    running,
    topicStopped,
    showResult,
    refresh: () => { start.reset(); void home.refetch(); },
    failedChoice: start.isError ? start.variables?.choice : undefined,
    start: (choice: MissionType) => {
      if (start.isPending || home.isError || home.isFetching || !home.data?.available_mission_types.includes(choice)) return;
      const afterMissionId = choice === "extra" ? home.data.mission?.mission_id : undefined;
      if (choice === "extra" && (home.data.status !== "completed" || !afterMissionId ||
        (running && afterMissionId !== running.id))) return;
      start.mutate({ choice, afterMissionId, practiceDate: home.data.practice_date }, {
        onSuccess: (mission) => {
          if (mission.status === "started") {
            setShowingResult(false);
            setRunning(runnerInput(mission));
          }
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
        setRunning(runnerInput(home.data.mission));
      }
    },
    returnHome,
  };
}
