import { useQuery, useQueryClient } from "@tanstack/react-query";

import { RequestError } from "../../api/onboarding";
import {
  readCalendar, readDailyResult, readSessions, readConfirmed, readProgress, readProgressArchive, type Progress, type Session,
} from "../../api/parentHistory";
import { readWorksheet } from "../../api/worksheetReview";
import type { Locale } from "../../shared/i18n/messages";

export type Parent = {
  kidId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
};

function useParentRead<T>(parent: Parent, key: string, read: (access: string) => Promise<T>,
  poll: number | false = false, updating?: (data: T) => boolean) {
  return useQuery({
    queryKey: ["parent", parent.kidId, key],
    retry: false,
    refetchInterval: ({ state }) => state.data && updating?.(state.data) ? 1500 : poll,
    gcTime: 0,
    queryFn: async () => {
      try {
        const access = parent.token();
        if (!access) throw new RequestError(401);
        return await read(access);
      } catch (error) {
        if (error instanceof RequestError && error.status === 401) parent.onUnauthorized();
        throw error;
      }
    },
  });
}

export function useDailyResult(parent: Parent) {
  return useParentRead(parent, "daily", (token) => readDailyResult(token, parent.kidId), 3000);
}

export function useSessions(parent: Parent, recent: boolean) {
  const client = useQueryClient();
  const query = useParentRead(parent, recent ? "recent" : "sessions",
    (token) => readSessions(token, parent.kidId, recent), recent ? 1500 : false);
  return { ...query, refetch: () => {
    if (recent) void client.invalidateQueries({ queryKey: ["parent", parent.kidId, "daily"] });
    if (recent) void client.invalidateQueries({ queryKey: ["parent", parent.kidId, "calendar"] });
    if (recent) void client.invalidateQueries({ queryKey: ["parent", parent.kidId, `progress-${parent.locale}`] });
    return query.refetch();
  } };
}

export function isProgressUpdating(data: Progress, latest?: Pick<Session, "practice_date" | "sequence">) {
  if (data.updating) return true;
  if (!latest || data.through_practice_date === null || data.through_sequence === null) return false;
  return data.through_practice_date < latest.practice_date ||
    (data.through_practice_date === latest.practice_date && data.through_sequence < latest.sequence);
}

export function useProgress(parent: Parent, latest: Session | undefined) {
  const updating = (data: Progress) => isProgressUpdating(data, latest);
  const query = useParentRead(parent, `progress-${parent.locale}`,
    (token) => readProgress(token, parent.kidId, parent.locale), 3000, updating);
  return { ...query, updating: query.data !== undefined && updating(query.data) };
}

export function useProgressArchive(parent: Parent, page: number) {
  return useParentRead(parent, `progress-archive-${parent.locale}-${page}`,
    (token) => readProgressArchive(token, parent.kidId, parent.locale, page));
}

export function useConfirmed(parent: Parent) {
  return useParentRead(parent, "confirmed", (token) => readConfirmed(token, parent.kidId));
}

export function useCalendar(parent: Parent) {
  return useParentRead(parent, "calendar", (token) => readCalendar(token, parent.kidId), 3000);
}

export function usePreviousPage(parent: Parent, id: string) {
  return useParentRead(parent, id, (token) => readWorksheet(token, id));
}
