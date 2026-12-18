import { useEffect, useRef } from "react";

/**
 * Call `fn` every `ms` while `enabled` — but only while the tab is visible.
 * A hidden tab stops polling and refreshes once when it becomes visible
 * again, so background tabs don't hammer the API (Railway rate-limits).
 */
export function usePolling(fn: () => unknown, ms: number, enabled: boolean) {
  const fnRef = useRef(fn);
  fnRef.current = fn;
  useEffect(() => {
    if (!enabled) return;
    let t: ReturnType<typeof setInterval> | null = null;
    const start = () => {
      if (!t) t = setInterval(() => fnRef.current(), ms);
    };
    const stop = () => {
      if (t) clearInterval(t);
      t = null;
    };
    const onVis = () => {
      if (document.hidden) stop();
      else {
        fnRef.current();
        start();
      }
    };
    if (!document.hidden) start();
    document.addEventListener("visibilitychange", onVis);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [ms, enabled]);
}
