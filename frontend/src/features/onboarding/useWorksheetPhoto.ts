import { useState, type ChangeEvent, type FormEvent } from "react";

import { RequestError } from "../../api/onboarding";
import { uploadApprovedPhoto } from "../../api/photoUpload";
import { prepareWorksheet } from "./prepareWorksheet";

type Candidate = Awaited<ReturnType<typeof prepareWorksheet>>;
type Stage = "choose" | "preparing" | "preview" | "sending" | "stopped" | "queued";

export function useWorksheetPhoto(kidId: string, token: () => string | null, onUnauthorized: () => void) {
  const documentKey = `knowdom.worksheet.${kidId}`;
  const [documentId, setDocumentId] = useState(() => sessionStorage.getItem(documentKey));
  const [stage, setStage] = useState<Stage>(documentId ? "queued" : "choose");
  const [candidate, setCandidate] = useState<Candidate>();
  const [approved, setApproved] = useState(false);
  const [error, setError] = useState<"photo.invalid" | "photo.uploadError" | "photo.duplicate">();

  function clear(next: "choose" | "stopped" | "queued") {
    if (next !== "queued") {
      sessionStorage.removeItem(documentKey);
      setDocumentId(null);
    }
    setCandidate(undefined);
    setApproved(false);
    setError(undefined);
    setStage(next);
  }

  function finishFocus(savedId: string) {
    if (sessionStorage.getItem(documentKey) === savedId) clear("choose");
  }

  async function select(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    if (!file || stage !== "choose") return;
    setStage("preparing");
    setError(undefined);
    try {
      setCandidate(await prepareWorksheet(file));
      setStage("preview");
    } catch {
      setError("photo.invalid");
      setStage("choose");
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (stage !== "preview" || !candidate || !approved) return;
    const access = token();
    if (!access) {
      onUnauthorized();
      return;
    }
    setStage("sending");
    setError(undefined);
    try {
      const upload = await uploadApprovedPhoto(access, kidId, candidate);
      sessionStorage.setItem(documentKey, upload.document_id);
      setDocumentId(upload.document_id);
      clear("queued");
    } catch (failure) {
      if (failure instanceof RequestError && failure.status === 401) {
        onUnauthorized();
        return;
      }
      setError(failure instanceof RequestError && failure.code === "duplicate_photo"
        ? "photo.duplicate" : "photo.uploadError");
      setStage("preview");
    }
  }

  return { stage, documentId, candidate, approved, setApproved, error, clear, finishFocus, select, submit };
}
