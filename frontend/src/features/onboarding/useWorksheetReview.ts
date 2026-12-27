import { QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { RequestError } from "../../api/onboarding";
import { confirmWorksheet, discardWorksheet, readWorksheet, retryWorksheet, type Receipt } from "../../api/worksheetReview";

export function useWorksheetReview(
  documentId: string, token: () => string | null, onUnauthorized: () => void, onRetake: () => void,
) {
  const [client] = useState(() => new QueryClient());
  const parentClient = useQueryClient();
  const [confirmKeys] = useState(() => new Map<string, string>());
  const [excluded, setExcluded] = useState<number[]>([]);
  const [discardKey] = useState(() => crypto.randomUUID());
  async function authorized<T>(action: (access: string) => Promise<T>) {
    try {
      const access = token();
      if (!access) throw new RequestError(401);
      return await action(access);
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) onUnauthorized();
      throw failure;
    }
  }

  const write = useMutation({
    mutationFn: authorizedWrite,
    gcTime: 0,
    onSuccess: (receipt) => {
      client.removeQueries({ queryKey: ["worksheet", documentId] });
      if (receipt) void parentClient.invalidateQueries({ queryKey: ["parent", receipt.kid_id, "confirmed"] });
      if (!receipt) onRetake();
    },
  }, client);
  const read = useQuery({
    queryKey: ["worksheet", documentId],
    queryFn: () => authorized((access) => readWorksheet(access, documentId)),
    enabled: !write.isPending && !write.isSuccess,
    retry: 1,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    refetchInterval: ({ state }) => state.status === "success" && state.data?.status === "pending"
      && state.data.photo_status !== "extraction_failed" ? 2000 : false,
    refetchIntervalInBackground: true,
  }, client);
  const retry = useMutation({
    mutationFn: () => authorized((access) => retryWorksheet(access, documentId)),
    gcTime: 0,
    onSettled: async () => { await read.refetch(); },
  }, client);
  const document = read.data;
  const confirmed = write.data ?? document?.receipt;
  const revision = document?.draft_revision;
  const items = document?.draft?.items ?? [];
  const canConfirm = revision != null && document?.coverage_allows_confirmation
    && document.usable.some((id) => !excluded.includes(id));

  function toggle(id: number) {
    setExcluded((ids) => ids.includes(id) ? ids.filter((row) => row !== id) : [...ids, id]);
  }

  function authorizedWrite(action: "confirm" | "discard"): Promise<Receipt | null> {
    return authorized(async (access) => {
      if (action === "discard") {
        await discardWorksheet(access, documentId, discardKey);
        return null;
      }
      if (!canConfirm || revision == null) throw new Error("Missing worksheet revision");
      const signature = `${revision}:${excluded.join(",")}`;
      const key = confirmKeys.get(signature) ?? crypto.randomUUID();
      confirmKeys.set(signature, key);
      return confirmWorksheet(access, documentId, key, revision, excluded);
    });
  }

  return {
    document, confirmed, items, excluded, toggle, canConfirm, busy: write.isPending || retry.isPending,
    retry: () => retry.mutate(),
    error: read.isError || write.isError || (retry.isError && document?.photo_status === "extraction_failed"),
    confirm: () => write.mutate("confirm"),
    discard: () => write.mutate("discard"),
    refresh: () => { setExcluded([]); write.reset(); retry.reset(); void read.refetch(); },
  };
}
