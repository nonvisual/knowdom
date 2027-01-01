import { recordKidActivity, type KidSession } from "../../api/kidAuth";

// Keep the deadline separate from the lesson's identity. Only the server
// can extend it; an offline tablet still locks at its last known deadline.
export function watchKidActivity(element: HTMLElement, session: KidSession, lock: () => void) {
  let deadline = session.expires_at ? Date.parse(session.expires_at) : 0;
  let stopped = false;
  let pending = false;
  let nextReport = 0;
  let timer: number;
  const events = ["pointerdown", "keydown", "click", "wheel"] as const;

  function stop() {
    stopped = true;
    window.clearTimeout(timer);
    for (const event of events) element.removeEventListener(event, interact, true);
    document.removeEventListener("visibilitychange", checkDeadline);
  }

  function expire() {
    stop();
    lock();
  }

  function checkDeadline() {
    window.clearTimeout(timer);
    const remaining = deadline - Date.now();
    if (remaining <= 0) expire();
    else timer = window.setTimeout(checkDeadline, remaining);
  }

  async function interact(event: Event) {
    if (!event.isTrusted || document.hidden || !session.session_id) return;
    const now = Date.now();
    if (now >= deadline) return expire();
    if (pending || now < nextReport) return;
    pending = true;
    nextReport = now + 5_000;
    try {
      const current = await recordKidActivity(session.session_id);
      if (stopped) return;
      if (current.status !== "unlocked" || current.session_id !== session.session_id
        || current.kid_id !== session.kid_id || !current.expires_at) return expire();
      deadline = Date.parse(current.expires_at);
      checkDeadline();
    } catch {
      // Retry on a later interaction. Never renew from a local event alone.
    } finally {
      pending = false;
    }
  }

  for (const event of events) element.addEventListener(event, interact, true);
  document.addEventListener("visibilitychange", checkDeadline);
  checkDeadline();
  return stop;
}
