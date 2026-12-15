import { useQuery, useQueryClient } from "@tanstack/react-query";

import { RequestError } from "../../api/onboarding";
import { readCalendar, readSessions, readConfirmed } from "../../api/parentHistory";
import { readWorksheet } from "../../api/worksheetReview";
import type { Locale } from "../../shared/i18n/messages";

export type Parent = {
  kidId: string;
  locale: Locale;
  token: () => string | null;
  onUnauthorized: () => void;
};

function useParentRead<T>(parent: Parent, key: string, read: (access: string) => Promise<T>) {
  return useQuery({
    queryKey: ["parent", parent.kidId, key],
    retry: false,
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
    return query.refetch();
  } };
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
