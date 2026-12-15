import { useState } from "react";

import { RequestError } from "../../api/onboarding";
import { confirmWorksheet, discardWorksheet, readWorksheet, type Receipt, type Worksheet } from "../../api/worksheetReview";

export function useWorksheetReview(
  documentId: string, token: () => string | null, onUnauthorized: () => void, onRetake: () => void,
) {
  const [document, setDocument] = useState<Worksheet>();
  const [receipt, setReceipt] = useState<Receipt>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [confirmKeys] = useState(() => new Map<string, string>());
  const [excluded, setExcluded] = useState<number[]>([]);
  const [discardKey] = useState(() => crypto.randomUUID());
  const confirmed = receipt ?? document?.receipt;
  const revision = document?.draft_revision;
  const items = document?.draft?.items ?? [];
  const canConfirm = revision != null && document?.usable.some((id) => !excluded.includes(id));

  function toggle(id: number) {
    setExcluded((ids) => ids.includes(id) ? ids.filter((row) => row !== id) : [...ids, id]);
  }

  async function run(action: (access: string) => Promise<void>) {
    const access = token();
    if (!access) {
      onUnauthorized();
      return;
    }
    setBusy(true);
    setError(false);
    try {
      await action(access);
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) onUnauthorized();
      else setError(true);
    } finally {
      setBusy(false);
    }
  }

  function confirm() {
    if (!canConfirm) return;
    void run(async (access) => {
      const signature = `${revision}:${excluded.join(",")}`;
      const key = confirmKeys.get(signature) ?? crypto.randomUUID();
      confirmKeys.set(signature, key);
      setReceipt(await confirmWorksheet(access, documentId, key, revision, excluded));
      setDocument(undefined);
    });
  }

  function refresh() {
    void run(async (access) => {
      const next = await readWorksheet(access, documentId);
      if (next.draft_revision !== revision) setExcluded([]);
      setDocument(next);
    });
  }

  function discard() {
    void run(async (access) => {
      await discardWorksheet(access, documentId, discardKey);
      onRetake();
    });
  }

  return { document, confirmed, items, excluded, toggle, canConfirm, busy, error, confirm, refresh, discard };
}
