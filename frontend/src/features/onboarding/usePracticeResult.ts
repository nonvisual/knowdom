import { useQuery } from "@tanstack/react-query";

import { RequestError } from "../../api/onboarding";
import { readPracticeResult } from "../../api/worksheetReview";

export function usePracticeResult(
  documentId: string, token: () => string | null, onUnauthorized: () => void,
) {
  return useQuery({
    queryKey: ["practice-result", documentId],
    retry: false,
    queryFn: async () => {
      try {
        const access = token();
        if (!access) throw new RequestError(401);
        return await readPracticeResult(access, documentId);
      } catch (error) {
        if (error instanceof RequestError && error.status === 401) onUnauthorized();
        throw error;
      }
    },
  });
}
