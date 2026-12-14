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
  const [confirmKeys] = useState(() => new Map<number, string>());
  const [discardKey] = useState(() => crypto.randomUUID());
  const confirmed = receipt ?? document?.receipt;
  const revision = document?.draft_revision;
  const item = document?.draft?.items[0];
  const canConfirm = document?.draft?.coverage === "complete" && revision != null
    && item?.legibility === "clear" && item.observed_answer !== null
    && item.topic_id === "A4" && (item.observed_mark === "correct" || item.observed_mark === "incorrect");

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
      const key = confirmKeys.get(revision) ?? crypto.randomUUID();
      confirmKeys.set(revision, key);
      setReceipt(await confirmWorksheet(access, documentId, key, revision));
    });
  }

  function refresh() {
    void run(async (access) => {
      setDocument(await readWorksheet(access, documentId));
    });
  }

  function discard() {
    void run(async (access) => {
      await discardWorksheet(access, documentId, discardKey);
      onRetake();
    });
  }

  return { document, confirmed, item, canConfirm, busy, error, confirm, refresh, discard };
}
