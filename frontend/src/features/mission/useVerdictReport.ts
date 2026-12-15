import { QueryClient, useMutation } from "@tanstack/react-query";

import { reportNumericVerdict, reportReason } from "../../api/numericMission";
import { RequestError } from "../../api/onboarding";

export const verdictReportClient = new QueryClient();
export const verdictReasons = reportReason.options;

export function useVerdictReport(mission: string, attempt: string, onUnauthorized: () => void) {
  return useMutation({
    mutationFn: (reason: unknown) =>
      reportNumericVerdict(mission, attempt, { reason: reportReason.parse(reason) }),
    onError: (error) => {
      if (error instanceof RequestError && error.status === 401) onUnauthorized();
    },
  }, verdictReportClient);
}
