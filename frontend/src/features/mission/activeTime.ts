import { useCallback, useRef } from "react";

export function activeTime(start: number, visible: boolean, initial = 0) {
  let total = initial;
  let since = visible ? start : null;
  function pause(now: number) {
    if (since !== null) total += Math.min(60_000, Math.max(0, now - since));
    since = null;
    return Math.round(total);
  }
  return {
    pause,
    interact(now: number) {
      pause(now);
      since = now;
    },
  };
}

const checkpoint = "practice:current";

function restore(id: string) {
  try {
    const saved = sessionStorage.getItem(checkpoint);
    sessionStorage.removeItem(checkpoint);
    if (saved?.startsWith(`${id}:`)) {
      const ms = Number(saved.slice(id.length + 1));
      if (Number.isSafeInteger(ms) && ms >= 0) return ms;
    }
  } catch {
    // Storage can be disabled on a shared tablet.
  }
  return 0;
}

export function useActiveTime(id: string) {
  const current = useRef<{ id: string; timer: ReturnType<typeof activeTime> } | null>(null);
  const attach = useCallback((control: HTMLElement | null) => {
    if (!control) return;
    const now = performance.now();
    const prior = current.current;
    const elapsed = prior?.id === id ? prior.timer.pause(now) : restore(id);
    const timer = activeTime(now, !document.hidden, elapsed);
    current.current = { id, timer };
    const listeners = new AbortController();
    const options = { signal: listeners.signal };
    const interact = () => {
      if (!document.hidden) timer.interact(performance.now());
    };
    for (const event of ["pointerdown", "keydown", "input"]) {
      document.addEventListener(event, interact, options);
    }
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) timer.pause(performance.now());
    }, options);
    window.addEventListener("pagehide", () => {
      const ms = timer.pause(performance.now());
      try {
        sessionStorage.setItem(checkpoint, `${id}:${ms}`);
      } catch {
        return;
      }
    }, options);
    return () => {
      timer.pause(performance.now());
      listeners.abort();
    };
  }, [id]);
  return { attach, measure: () => current.current?.timer.pause(performance.now()) };
}
