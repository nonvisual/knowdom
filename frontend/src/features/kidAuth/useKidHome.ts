import { QueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import {
  clearPendingStart, missionSize, readKidHome, startPractice,
  type KidPracticeHome, type MissionSlot, type MissionStart, type PracticeMission,
} from "../../api/firstMission";
import { RequestError } from "../../api/onboarding";
import { allowedSide, hasSideChoice, sideOptions } from "./kidMissionChoices";
import type { SideMissionSelection } from "./SideMissionChooser";

const homeKey = ["kid-home"] as const;

function runnerInput(mission: PracticeMission, slot: MissionSlot) {
  return {
    id: mission.mission_id, curriculum: mission.source_receipt_id === null,
    count: missionSize(mission), slot,
  };
}

function chooserScope(view: KidPracticeHome) {
  return `${view.practice_date}:${view.side.latest_mission_id ?? ""}`;
}

function mustRefresh(error: RequestError) {
  return error.code === "mission_type_unavailable" || error.code === "waiting_for_confirmation"
    || error.code === "idempotency_conflict";
}

function canOpen(mission: PracticeMission, command: MissionStart, current?: KidPracticeHome) {
  if (mission.status !== "started" || mission.practice_date !== command.body.practice_date) return false;
  if (!current) return true;
  if (current.practice_date !== mission.practice_date) return false;
  const saved = current[command.slot].mission;
  if (!saved) return true;
  if (saved.mission_id === mission.mission_id) return saved.status === "started";
  return command.slot === "side" && saved.mission_id === command.body.latest_side_mission_id;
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
  const [chooser, setChooser] = useState<string>();
  const [focusSideAction, setFocusSideAction] = useState(false);
  const [notice, setNotice] = useState<"topic-paused" | "completed" | "expired" | "side-unavailable">();
  const awaitingStart = useRef(false);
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
  const start = useMutation({ mutationFn: startPractice }, client);
  const view = home.isError ? undefined : home.data;
  const options = view && sideOptions(view);
  const chooserOpen = Boolean(chooser && view && chooser === chooserScope(view));
  const busy = home.isFetching || start.isPending;
  const failedStart = start.isError;

  const showResult = useCallback(() => setShowingResult(true), []);
  const updateBalance = useCallback((balance: number) => {
    client.setQueryData<KidPracticeHome>(homeKey, (current) => current && { ...current, balance });
  }, [client]);

  function reload() {
    awaitingStart.current = false;
    setChooser(undefined);
    setFocusSideAction(false);
    start.reset();
    void client.resetQueries({ queryKey: homeKey });
  }

  function returnHome(reason?: "topic-paused") {
    setNotice(reason);
    reload();
    setShowingResult(false);
    setRunning(undefined);
  }

  function run(mission: PracticeMission, slot: MissionSlot) {
    setChooser(undefined);
    setNotice(undefined);
    setShowingResult(false);
    setRunning(runnerInput(mission, slot));
  }

  function sendStart(command: MissionStart) {
    if (busy || awaitingStart.current) return;
    awaitingStart.current = true;
    start.mutate(command, {
      onSuccess: (mission) => {
        awaitingStart.current = false;
        if (canOpen(mission, command, client.getQueryData<KidPracticeHome>(homeKey))) {
          run(mission, command.slot);
        } else {
          if (!showingResult) setNotice(mission.status === "completed" ? "completed" : "expired");
          reload();
        }
      },
      onError: (error) => {
        awaitingStart.current = false;
        if (!(error instanceof RequestError)) return;
        if (error.status === 401) onUnauthorized();
        else if (mustRefresh(error)) {
          clearPendingStart(command.slot);
          if (command.slot === "side" && error.code === "mission_type_unavailable") setNotice("side-unavailable");
          reload();
        }
      },
    });
  }

  return {
    client, view, options, busy, running, notice, showResult, showingResult, updateBalance, returnHome, chooserOpen,
    failedStart, focusSideAction,
    error: home.isError || failedStart,
    refresh: () => { if (!failedStart) void home.refetch(); },
    retryStart: () => { if (failedStart && start.variables) sendStart(start.variables); },
    startMain: () => {
      if (!failedStart && view?.main.status === "ready") {
        sendStart({ slot: "main", body: { practice_date: view.practice_date } });
      }
    },
    startSide: (selection: SideMissionSelection) => {
      if (!view || !options || !chooserOpen || failedStart || view.side.mission?.status === "started") return;
      const selected = allowedSide(selection, options);
      if (selected) sendStart({ slot: "side", body: {
        practice_date: view.practice_date, latest_side_mission_id: view.side.latest_mission_id, selection: selected,
      } });
    },
    openChooser: () => {
      if (view && options && !busy && !failedStart && hasSideChoice(options) && view.side.mission?.status !== "started") {
        setNotice(undefined);
        setFocusSideAction(false);
        setChooser(chooserScope(view));
      }
    },
    closeChooser: () => {
      if (!busy && !failedStart) {
        setChooser(undefined);
        setFocusSideAction(showingResult);
      }
    },
    resume: (slot: MissionSlot) => {
      const mission = view?.[slot].mission;
      if (!busy && !failedStart && mission?.status === "started") run(mission, slot);
    },
  };
}
