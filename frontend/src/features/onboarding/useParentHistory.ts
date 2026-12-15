import { useQuery, useQueryClient } from "@tanstack/react-query";

import { RequestError } from "../../api/onboarding";
import { readCalendar, readSessions, readConfirmed, readProgress } from "../../api/parentHistory";
import { readWorksheet } from "../../api/worksheetReview";
import type { Locale } from "../../shared/i18n/messages";

export type Parent = {
  kidId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
};

function useParentRead<T>(parent: Parent, key: string, read: (access: string) => Promise<T>,
  updating?: (data: T) => boolean) {
  return useQuery({
    queryKey: ["parent", parent.kidId, key],
    retry: false,
    refetchInterval: ({ state }) => state.data && updating?.(state.data) ? 1500 : false,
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

export function useSessions(parent: Parent, recent: boolean) {
  const client = useQueryClient();
  const query = useParentRead(parent, recent ? "recent" : "sessions",
    (token) => readSessions(token, parent.kidId, recent));
  return { ...query, refetch: () => {
    if (recent) void client.invalidateQueries({ queryKey: ["parent", parent.kidId, "calendar"] });
    if (recent) void client.invalidateQueries({ queryKey: ["parent", parent.kidId, `progress-${parent.locale}`] });
    return query.refetch();
  } };
}

export function useProgress(parent: Parent) {
  return useParentRead(parent, `progress-${parent.locale}`,
    (token) => readProgress(token, parent.kidId, parent.locale), (data) => data.updating);
}

export function useConfirmed(parent: Parent) {
  return useParentRead(parent, "confirmed", (token) => readConfirmed(token, parent.kidId));
}

export function useCalendar(parent: Parent) {
  return useParentRead(parent, "calendar", (token) => readCalendar(token, parent.kidId));
}

export function usePreviousPage(parent: Parent, id: string) {
  return useParentRead(parent, id, (token) => readWorksheet(token, id));
}
