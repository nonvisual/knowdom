import { useState, type FormEvent } from "react";

import { issuePairing, setupPin } from "../../api/kidAuth";
import { RequestError } from "../../api/onboarding";

type Message =
  | "tablet.pinReady" | "tablet.pinExists" | "tablet.setFirst" | "tablet.copied" | "tablet.error" | "tablet.pinMismatch";

export function useTabletSetup(token: () => string | null, onUnauthorized: () => void) {
  const [busy, setBusy] = useState(false);
  const [pinReady, setPinReady] = useState(false);
  const [message, setMessage] = useState<Message>();
  const [code, setCode] = useState<string>();
  const [visible, setVisible] = useState(false);

  async function run(action: (access: string) => Promise<void>) {
    const access = token();
    if (!access) {
      onUnauthorized();
      return;
    }
    setBusy(true);
    setMessage(undefined);
    try {
      await action(access);
    } catch (error) {
      if (error instanceof RequestError && error.status === 401) onUnauthorized();
      else if (error instanceof RequestError && error.code === "pin_already_set") {
        setPinReady(true);
        setMessage("tablet.pinExists");
      } else if (error instanceof RequestError && error.status === 404) setMessage("tablet.setFirst");
      else setMessage("tablet.error");
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const pin = String(data.get("pin"));
    if (pin !== data.get("confirmation")) {
      setMessage("tablet.pinMismatch");
      return;
    }
    form.reset();
    void run(async (access) => {
      await setupPin(access, { pin });
      setPinReady(true);
      setMessage("tablet.pinReady");
    });
  }

  async function copy(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setMessage("tablet.copied");
    } catch {
      setVisible(true);
    }
  }

  function generate() {
    void run(async (access) => {
      setVisible(false);
      setCode(undefined);
      setCode(await issuePairing(access));
      setPinReady(true);
    });
  }

  return { busy, pinReady, message, code, visible, setVisible, generate, save, copy };
}
